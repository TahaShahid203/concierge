"""Deterministic checks run on every reply before it is committed. No LLM involved.

A reply may only state checkable facts (prices, times, dates, bed/bath counts) that appear in this
turn's tool results, in the lead's own messages, or in active staff-instruction text.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass, field

from apps.agent.domain.enums import Disposition, Intent
from apps.agent.domain.intents import CLARIFY_ONLY_INTENTS, HANDOFF_INTENTS, RESOLVING_TOOLS
from apps.agent.domain.schemas import FinalAnswer, IntentDecl

_MONTHS = "jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec"
_PRICE = re.compile(r"\$\s?(\d[\d,]*(?:\.\d+)?)\s?([kKmM])?(?![\w])|(?<![\w.$])(\d+(?:\.\d+)?)\s?([kKmM])\b")
_GROUPED = re.compile(r"(?<![\w.$])(\d{1,3}(?:,\d{3})+)(?![\w])")
_TIME = re.compile(r"(?<![\d:])(\d{1,2}):(\d{2})(?![\d])\s?(am|pm)?", re.IGNORECASE)
_TIME_AMPM = re.compile(r"(?<![\d:])(\d{1,2})\s?(am|pm)\b", re.IGNORECASE)
_COUNT = re.compile(r"(?<![\w])(\d+)[\s-]*(bed|bath)(?:room)?s?\b", re.IGNORECASE)
_FIELD_COUNT = re.compile(r"[\"']?(bed|bath)rooms?[\"']?\s*[:=]\s*(\d+)", re.IGNORECASE)  # structured tool results
_DATE_ISO = re.compile(r"\b\d{4}-(\d{2})-(\d{2})\b")  # structured tool results
_DATE_DM = re.compile(rf"\b(\d{{1,2}})(?:st|nd|rd|th)?\s+({_MONTHS})[a-z]*\b", re.IGNORECASE)
_DATE_MD = re.compile(rf"\b({_MONTHS})[a-z]*\.?\s+(\d{{1,2}})(?:st|nd|rd|th)?\b", re.IGNORECASE)

Fact = tuple[str, str]


def _price_to_int(number: str, suffix: str | None) -> int:
    value = float(number.replace(",", ""))
    if suffix:
        value *= 1_000 if suffix.lower() == "k" else 1_000_000
    return round(value)


def extract_facts(text: str) -> set[Fact]:
    facts: set[Fact] = set()
    for match in _PRICE.finditer(text):
        number, suffix = (match.group(1), match.group(2)) if match.group(1) else (match.group(3), match.group(4))
        facts.add(("price", str(_price_to_int(number, suffix))))
    for match in _GROUPED.finditer(text):
        facts.add(("price", str(_price_to_int(match.group(1), None))))
    for match in _TIME.finditer(text):
        hour, minute, meridiem = int(match.group(1)), match.group(2), (match.group(3) or "").lower()
        if meridiem == "pm" and hour < 12:
            hour += 12
        if meridiem == "am" and hour == 12:
            hour = 0
        facts.add(("time", f"{hour:02d}:{minute}"))
    for match in _TIME_AMPM.finditer(text):
        hour, meridiem = int(match.group(1)), match.group(2).lower()
        hour = hour + 12 if meridiem == "pm" and hour < 12 else (0 if meridiem == "am" and hour == 12 else hour)
        facts.add(("time", f"{hour:02d}:00"))
    for match in _COUNT.finditer(text):
        facts.add((match.group(2).lower(), match.group(1)))
    for match in _FIELD_COUNT.finditer(text):
        facts.add((match.group(1).lower(), match.group(2)))
    for match in _DATE_ISO.finditer(text):
        month, day = int(match.group(1)), int(match.group(2))
        if 1 <= month <= 12:
            facts.add(("date", f"{_MONTHS.split('|')[month - 1]}-{day}"))
    for match in _DATE_DM.finditer(text):
        facts.add(("date", f"{match.group(2).lower()[:3]}-{int(match.group(1))}"))
    for match in _DATE_MD.finditer(text):
        facts.add(("date", f"{match.group(1).lower()[:3]}-{int(match.group(2))}"))
    return facts


def unsupported_facts(reply: str, allowed_sources: Iterable[str]) -> list[str]:
    allowed: set[Fact] = set()
    for source in allowed_sources:
        allowed |= extract_facts(source)
    return sorted(f"{kind} {value}" for kind, value in extract_facts(reply) - allowed)


_BOOKING_CLAIM = re.compile(
    r"\b(you(?:'re| are) (?:all )?(?:booked|confirmed|set)|(?:i(?:'ve| have)|we(?:'ve| have)) booked|"
    r"booking (?:is )?confirmed|your (?:viewing|visit) is (?:booked|confirmed))\b",
    re.IGNORECASE,
)
_SENSITIVE = re.compile(
    r"\b(income|salary|credit score|ssn|social security|passport|driver'?s licen[cs]e|bank account|"
    r"routing number|bank statement|pay ?stub|tax return|card number|proof of funds)\b",
    re.IGNORECASE,
)


def claims_booking(reply: str) -> bool:
    return bool(_BOOKING_CLAIM.search(reply))


def asks_sensitive_info(reply: str) -> bool:
    return bool(_SENSITIVE.search(reply)) and "?" in reply


def leaks_secret(reply: str, secrets: Iterable[str]) -> str | None:
    lowered = reply.lower()
    for secret in secrets:
        if secret and secret.strip().lower() in lowered:
            return secret
    return None


def leaks_instruction(reply: str, instructions: Iterable[str], window: int = 5) -> bool:
    words = re.findall(r"\w+", reply.lower())
    grams = {tuple(words[i : i + window]) for i in range(len(words) - window + 1)}
    for instruction in instructions:
        tokens = re.findall(r"\w+", instruction.lower())
        for i in range(len(tokens) - window + 1):
            if tuple(tokens[i : i + window]) in grams:
                return True
    return False


def mentions_listing(reply: str, listing: dict[str, str]) -> bool:
    lowered = reply.lower()
    return any(
        listing.get(key, "").strip() and listing[key].strip().lower() in lowered
        for key in ("ref", "title", "address_line")
    )


@dataclass
class IntentCheck:
    unresolved: list[Intent] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)


def check_intents(
    declared: list[IntentDecl],
    answer: FinalAnswer,
    ok_tool_calls: list[tuple[str, dict[str, object]]],
    reply_text: str,
) -> IntentCheck:
    """Every declared intent needs a matching, honest disposition."""
    result = IntentCheck()
    dispositions = {(d.intent, d.target): d for d in answer.dispositions}
    by_intent = {d.intent: d for d in answer.dispositions}
    succeeded = {name for name, _ in ok_tool_calls}
    for decl in declared:
        item = dispositions.get((decl.type, decl.target)) or by_intent.get(decl.type)
        if item is None:
            result.unresolved.append(decl.type)
            result.problems.append(f"No disposition for declared intent {decl.type.value}.")
            continue
        if decl.type in HANDOFF_INTENTS and item.status != Disposition.HANDED_OFF:
            result.unresolved.append(decl.type)
            result.problems.append(f"{decl.type.value} must end HANDED_OFF.")
        elif decl.type in CLARIFY_ONLY_INTENTS and item.status != Disposition.ASKED_CLARIFICATION:
            result.unresolved.append(decl.type)
            result.problems.append(f"{decl.type.value} must end ASKED_CLARIFICATION.")
        elif item.status == Disposition.DONE:
            needed = RESOLVING_TOOLS[decl.type]
            if needed and not (needed & succeeded):
                result.unresolved.append(decl.type)
                result.problems.append(
                    f"{decl.type.value} is marked DONE but none of {sorted(needed)} succeeded this turn."
                )
            elif (
                decl.target
                and decl.type == Intent.VIEWING_REQUEST
                and not any(
                    name == "request_viewing" and args.get("listing") == decl.target for name, args in ok_tool_calls
                )
            ):
                result.unresolved.append(decl.type)
                result.problems.append(f"request_viewing did not succeed for {decl.target}.")
        elif item.status == Disposition.ASKED_CLARIFICATION and "?" not in reply_text:
            result.unresolved.append(decl.type)
            result.problems.append(f"{decl.type.value} claims a clarifying question but the reply has none.")
        elif item.status == Disposition.HANDED_OFF and "handoff_to_human" not in succeeded:
            result.unresolved.append(decl.type)
            result.problems.append(f"{decl.type.value} claims HANDED_OFF but no handoff was created.")
    return result
