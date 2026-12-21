"""Handoff validation and priority. Pure: generic summaries are rejected here."""

from __future__ import annotations

import re
from datetime import datetime, timedelta

from apps.conversations.domain.enums import HandoffCategory, HandoffPriority

MIN_PART_CHARS = 20
GENERIC_PHRASES = (
    "error",
    "unable to help",
    "needs help",
    "needs assistance",
    "user needs",
    "n/a",
    "unknown",
    "see conversation",
    "something went wrong",
    "not sure",
    "tbd",
)
EMERGENCY_WORDS = ("gas", "fire", "flood", "injur", "locked in", "smoke", "burst pipe")


class HandoffRejected(ValueError):
    pass


def validate_parts(lead_wants: str, already_done: str, human_must_do: str) -> None:
    for label, text in (("lead_wants", lead_wants), ("already_done", already_done), ("human_must_do", human_must_do)):
        cleaned = text.strip()
        if len(cleaned) < MIN_PART_CHARS:
            raise HandoffRejected(f"{label} must be at least {MIN_PART_CHARS} characters and specific")
        lowered = cleaned.lower()
        if any(lowered == g or (len(cleaned) < 40 and g in lowered) for g in GENERIC_PHRASES):
            raise HandoffRejected(f"{label} is too generic; say exactly what the lead needs")


def has_emergency_words(text: str) -> bool:
    lowered = text.lower()
    return any(re.search(rf"\b{re.escape(w)}", lowered) for w in EMERGENCY_WORDS)


def compute_priority(
    category: HandoffCategory,
    lead_text: str,
    now: datetime,
    booking_starts: list[datetime],
) -> HandoffPriority:
    if has_emergency_words(lead_text):
        return HandoffPriority.URGENT
    if category == HandoffCategory.ACCESS_PROBLEM and any(
        abs(now - start) <= timedelta(hours=1) for start in booking_starts
    ):
        return HandoffPriority.URGENT
    return HandoffPriority.NORMAL
