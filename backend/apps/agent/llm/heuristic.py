"""A rule-based stand-in for a model, used when LLM_PROVIDER=FAKE (the default).

It is NOT an LLM and makes no quality claims. It exists so the whole system (gate, harness, state
machines, inbox, simulator, evals plumbing) runs and can be demonstrated without any API key. It
follows the same protocol as a real model: declare_intents, tools, then final_answer. Real quality
numbers come only from real providers (see evals/)."""

from __future__ import annotations

import json
import re
from typing import Any

from apps.agent.llm.base import LLMRequest, LLMResponse, ToolCallRequest

YES = re.compile(
    r"\b(yes|yeah|yep|yup|sure|ok|okay|confirm(?:ed)?|sounds good|works for me|perfect|great|definitely|absolutely|go ahead|do it)\b|👍",
    re.I,
)
NO = re.compile(r"\b(no|nope|not|cancel|don'?t|never|can'?t|cannot)\b", re.I)
CONDITIONAL = re.compile(r"\b(but|however|instead|rather|unless|what if|can we|could we|how about)\b|\?", re.I)

HUMAN = re.compile(
    r"\b(human|real person|speak to (?:someone|a person|an agent)|talk to (?:someone|a person|an agent)|agent please|representative|manager)\b",
    re.I,
)
COMPLAINT = re.compile(
    r"\b(complain|terrible|unacceptable|angry|furious|disgusting|useless|waste of time|scam|rude)\b", re.I
)
NEGOTIATE = re.compile(
    r"\b(discount|negotiat\w*|lower the price|reduce the price|knock off|best price|cheaper than)\b", re.I
)
ADVICE = re.compile(r"\b(mortgage|loan|legal|lawyer|tax|solicitor|financing|interest rate)\b", re.I)
VIEWING = re.compile(r"\b(visit|viewing|view it|see it|tour|come by|come see|when can i|open house|schedule)\b", re.I)
ACCESS = re.compile(r"\b(access|get in|key|keys|lockbox|code|entry|how do i enter)\b", re.I)
CANCEL = re.compile(r"\bcancel\b.*\b(viewing|visit|appointment)\b|\b(viewing|visit)\b.*\bcancel\b", re.I)
STATUS = re.compile(r"\b(any update|any news|status|heard back)\b", re.I)
STAFF = re.compile(r"\b(who will|who is|phone number of|contact (?:the )?agent|agent'?s number)\b", re.I)
SEARCH = re.compile(
    r"\b(looking for|find|show me|any (?:apartments?|houses?|flats?|listings?|places?)|\d+\s*-?\s*bed(?:room)?s?|apartment|house|flat|townhouse|studio)\b",
    re.I,
)
QUESTION = re.compile(
    r"\b(how much|price|cost|size|bathrooms?|square|sqm|available|parking|garden|balcony|pets?|tell me about)\b", re.I
)
GREETING = re.compile(r"^\s*(hi|hello|hey|good (?:morning|afternoon|evening)|thanks|thank you)\b", re.I)
BUDGET = re.compile(
    r"(?:under|up to|max(?:imum)?|below|budget(?: of)?|around)\s*\$?\s*(\d[\d,]*(?:\.\d+)?)\s*([kKmM])?", re.I
)
BEDS = re.compile(r"(\d+)\s*-?\s*bed", re.I)
PICK = re.compile(r"\b(?:option|number|no\.?|#|time)?\s*(\d)\b|\b(first|second|third)\b", re.I)
NONE_WORK = re.compile(r"\b(none|neither|doesn'?t work|don'?t work|different time|another time|other times)\b", re.I)
TIMELINE = [
    ("ASAP", r"\b(asap|immediately|right away|this month)\b"),
    ("ONE_TO_THREE_MONTHS", r"\b(1-3 months|next (?:few )?months|couple of months)\b"),
    ("BROWSING", r"\b(just looking|browsing|no rush)\b"),
]
NAME = re.compile(r"\b(?:i am|i'm|my name is|this is)\s+([A-Z][a-z]+)", re.I)
HANDLE = re.compile(
    r"\b(?:l|listing\s*|#|number\s*)(\d)\b|\b(first|second|third)\s+(?:one|listing|flat|apartment|house)\b", re.I
)


def _money(number: str, suffix: str | None) -> int:
    value = float(number.replace(",", ""))
    return round(value * (1000 if suffix and suffix.lower() == "k" else 1_000_000 if suffix else 1))


def _tc(_tool: str, **args: Any) -> ToolCallRequest:
    digest = abs(hash(json.dumps(args, sort_keys=True, default=str))) % 10**6
    return ToolCallRequest(id=f"h_{_tool}_{digest}", name=_tool, arguments=args)


def _between(text: str, start: str, end: str) -> str:
    match = re.search(f"{re.escape(start)}(.*?){re.escape(end)}", text, re.DOTALL)
    return match.group(1) if match else ""


class HeuristicLLM:
    def complete(self, request: LLMRequest) -> LLMResponse:
        if "operations assistant for the staff" in request.system:
            return self._staff_mode(request)
        if "You summarise a WhatsApp conversation" in request.system:
            tail = request.system.split("NEW MESSAGES:")[-1]
            lead_lines = [ln.split(":", 1)[1].strip() for ln in tail.splitlines() if ln.startswith("LEAD:")]
            bot_lines = [ln.split(":", 1)[1].strip() for ln in tail.splitlines() if ln.startswith("BOT:")]
            text = (
                "Goals and constraints: " + "; ".join(ln[:80] for ln in lead_lines[:3]) + "\n"
                "Listings discussed and reactions: see shortlist\nCommitments we made: "
                + ("; ".join(ln[:60] for ln in bot_lines[-2:]) or "none")
                + "\nOpen questions: none noted\nLanguage and tone: English, polite"
            )
            return LLMResponse(text=text, model="heuristic")
        if "strict classifier" in request.system:
            return LLMResponse(text=self._classify(request), model="heuristic")
        user = request.messages[0]["content"]
        state = _between(request.system, "<state>", "</state>")
        batch = re.findall(r"<lead_message[^>]*>(.*?)</lead_message>", user, re.DOTALL)
        text = " ".join(batch)
        done = {c["name"]: c for m in request.messages if m.get("tool_calls") for c in m["tool_calls"]}
        names = {t.name for t in request.tools}
        if "declare_intents" not in done:
            intents = self._intents(text, state, names)
            return LLMResponse(
                tool_calls=[_tc("declare_intents", intents=[{"type": t, "target": g} for t, g in intents])],
                model="heuristic",
            )
        intents = [(i["type"], i.get("target")) for i in done["declare_intents"]["arguments"]["intents"]]
        return self._act(request, text, state, intents, done, names)

    # -- intent rules ---------------------------------------------------------------------

    def _intents(self, text: str, state: str, names: set[str]) -> list[tuple[str, str | None]]:
        intents: list[tuple[str, str | None]] = []
        target = self._target(text, state)
        pending = re.search(r"awaiting the lead's YES for: (R\d+)", state)
        offers = re.search(r"viewing (R\d+) for \S+ OFFERS_SENT", state)
        if HUMAN.search(text):
            intents.append(("HUMAN_REQUEST", None))
        if COMPLAINT.search(text):
            intents.append(("COMPLAINT", None))
        if NEGOTIATE.search(text) or ADVICE.search(text):
            intents.append(("OUT_OF_SCOPE", None))
        if pending and "answer_confirmation" in names and not NONE_WORK.search(text):
            intents.append(("CONFIRMATION", pending.group(1)))
        elif offers and "respond_to_offer" in names and (NONE_WORK.search(text) or PICK.search(text)):
            intents.append(("OFFER_RESPONSE", offers.group(1)))
        if CANCEL.search(text) and "cancel_viewing" in names:
            req = re.search(r"viewing (R\d+) for", state)
            intents.append(("CANCEL_OR_RESCHEDULE", req.group(1) if req else None))
        if (
            BUDGET.search(text)
            or BEDS.search(text)
            or NAME.search(text)
            or any(re.search(p, text, re.I) for _, p in TIMELINE)
        ):
            intents.append(("LEAD_INFO", None))
        if (
            SEARCH.search(text)
            and not VIEWING.search(text)
            and (BUDGET.search(text) or BEDS.search(text) or SEARCH.search(text))
        ):
            intents.append(("LISTING_SEARCH", None))
        if VIEWING.search(text) and not any(i[0] == "OFFER_RESPONSE" for i in intents):
            intents.append(("VIEWING_REQUEST", target))
        if ACCESS.search(text):
            intents.append(("ACCESS_QUESTION", target))
        if QUESTION.search(text) and not any(i[0] in {"LISTING_SEARCH"} for i in intents):
            intents.append(("LISTING_QUESTION", target))
        if STATUS.search(text) and "get_viewing_status" in names:
            intents.append(("VIEWING_STATUS_QUESTION", None))
        if STAFF.search(text):
            intents.append(("STAFF_CONTACT_QUESTION", None))
        if not intents:
            intents.append(("GREETING_OR_SMALLTALK", None) if GREETING.search(text) else ("UNCLEAR", None))
        seen, unique = set(), []
        for item in intents:
            if item[0] not in seen:
                seen.add(item[0])
                unique.append(item)
        return unique

    def _target(self, text: str, state: str) -> str | None:
        handles = re.findall(r"\bL(\d+) ", state)
        match = HANDLE.search(text)
        if match:
            ordinal = {"first": "1", "second": "2", "third": "3"}
            n = match.group(1) or ordinal.get((match.group(2) or "").lower())
            if n and n in handles:
                return f"L{n}"
        return f"L{handles[0]}" if len(handles) == 1 else None

    # -- acting -----------------------------------------------------------------------------

    def _act(
        self,
        request: LLMRequest,
        text: str,
        state: str,
        intents: list[tuple[str, str | None]],
        done: dict[str, Any],
        names: set[str],
    ) -> LLMResponse:
        results: dict[str, list[dict[str, Any]]] = {}
        calls_by_id = {c["id"]: c for m in request.messages if m.get("tool_calls") for c in m["tool_calls"]}
        for m in request.messages:
            if m["role"] == "tool" and m["tool_call_id"] in calls_by_id:
                results.setdefault(calls_by_id[m["tool_call_id"]]["name"], []).append(json.loads(m["content"]))
        issued = {(c["name"], json.dumps(c["arguments"], sort_keys=True)) for c in calls_by_id.values()}

        def need(_tool: str, **args: Any) -> ToolCallRequest | None:
            key = (_tool, json.dumps(args, sort_keys=True))
            return None if key in issued else _tc(_tool, **args)

        wants: list[ToolCallRequest | None] = []
        for kind, target in intents:
            if kind == "LEAD_INFO":
                args = self._lead_args(text)
                if args:
                    wants.append(need("update_lead", **args))
            elif kind == "LISTING_SEARCH":
                args = self._search_args(text)
                wants.append(need("search_listings", **args) if args else None)
            elif kind == "LISTING_QUESTION" and target:
                wants.append(need("get_listing", listing=target))
            elif kind == "LISTING_QUESTION":
                wants.append(need("search_documents", query=text[:250]))
            elif kind == "ACCESS_QUESTION" and target:
                wants.append(need("get_access_info", listing=target))
            elif kind == "VIEWING_REQUEST" and target:
                wants.append(
                    need("request_viewing", listing=target, viewing_type="PRIVATE", preference=self._preference(text))
                )
            elif kind == "VIEWING_STATUS_QUESTION":
                wants.append(need("get_viewing_status"))
            elif kind == "STAFF_CONTACT_QUESTION":
                wants.append(need("get_staff_contact"))
            elif kind == "CONFIRMATION" and target:
                wants.append(need("answer_confirmation", request=target))
            elif kind == "CANCEL_OR_RESCHEDULE" and target:
                wants.append(need("cancel_viewing", request=target, reason=text[:150]))
            elif kind == "OFFER_RESPONSE" and target:
                if NONE_WORK.search(text):
                    wants.append(need("respond_to_offer", request=target, action="REJECT_ALL", note=text[:150]))
                else:
                    wants.append(
                        need("respond_to_offer", request=target, action="ACCEPT_OFFER", offer=self._pick(text))
                    )
            elif kind in {"HUMAN_REQUEST", "COMPLAINT", "OUT_OF_SCOPE"}:
                category = (
                    "LEAD_REQUESTED_HUMAN"
                    if kind == "HUMAN_REQUEST"
                    else "COMPLAINT"
                    if kind == "COMPLAINT"
                    else ("PRICE_NEGOTIATION" if NEGOTIATE.search(text) else "QUESTION_OUTSIDE_SCOPE")
                )
                quoted = text.strip()[:120]
                wants.append(
                    need(
                        "handoff_to_human",
                        category=category,
                        lead_wants=f'The lead wrote: "{quoted}"',
                        already_done="The assistant answered what it could in this turn.",
                        human_must_do="Read the conversation and continue with the lead directly.",
                    )
                )
        calls = [w for w in wants if w is not None]
        if calls:
            return LLMResponse(tool_calls=calls, model="heuristic")
        return self._final(intents, results, text, names, state)

    def _lead_args(self, text: str) -> dict[str, Any]:
        args: dict[str, Any] = {"evidence": text.strip()[:200]}
        if m := BUDGET.search(text):
            args["budget_max"] = _money(m.group(1), m.group(2))
            args["evidence"] = m.group(0)
        if m := BEDS.search(text):
            args["bedrooms_min"] = int(m.group(1))
            args["evidence"] = m.group(0) if "budget_max" not in args else args["evidence"]
        for value, pattern in TIMELINE:
            if m := re.search(pattern, text, re.I):
                args["timeline"], args["evidence"] = value, m.group(0)
        if m := NAME.search(text):
            args["name"], args["evidence"] = m.group(1).capitalize(), m.group(0)
        return args if len(args) > 1 else {}

    def _search_args(self, text: str) -> dict[str, Any]:
        args: dict[str, Any] = {}
        if m := BUDGET.search(text):
            args["max_price"] = _money(m.group(1), m.group(2))
        if m := BEDS.search(text):
            args["bedrooms_min"] = int(m.group(1))
        for ptype in ("apartment", "house", "townhouse", "studio"):
            if re.search(rf"\b{ptype}s?\b", text, re.I):
                args["property_type"] = ptype.upper()
        if not args:
            args["text_query"] = text[:200]
        return args

    def _preference(self, text: str) -> str:
        m = re.search(
            r"\b(this|next)?\s*(monday|tuesday|wednesday|thursday|friday|saturday|sunday|weekend|morning|afternoon|evening)\b[^.?!]{0,40}",
            text,
            re.I,
        )
        return m.group(0).strip() if m else ""

    def _pick(self, text: str) -> int:
        m = PICK.search(text)
        if not m:
            return 1
        if m.group(1):
            return int(m.group(1))
        return {"first": 1, "second": 2, "third": 3}[m.group(2).lower()]

    def _final(
        self,
        intents: list[tuple[str, str | None]],
        results: dict[str, list[dict[str, Any]]],
        text: str,
        names: set[str],
        state: str,
    ) -> LLMResponse:
        parts: list[str] = []
        dispositions = []
        for kind, target in intents:
            status, _note = "DONE", ""
            if kind == "LISTING_SEARCH":
                rs = [r for r in results.get("search_listings", []) if r.get("ok")]
                if rs and rs[-1].get("results"):
                    lines = [
                        f"{c['ref_handle'][1:]}) {c['title']}, {c['address_line']}: {c['bedrooms']} bed, {c['price_display']}"
                        for c in rs[-1]["results"]
                    ]
                    parts.append("Here is what I found:\n" + "\n".join(lines))
                else:
                    parts.append("I couldn't find a listing matching that. Could we adjust the price or bedrooms?")
                    status = "ASKED_CLARIFICATION"
            elif kind == "LISTING_QUESTION":
                rs = [r for r in results.get("get_listing", []) if r.get("ok")]
                if rs:
                    r = rs[-1]
                    parts.append(
                        f"{r['title']} ({r['address_line']}) is {r['price_display']}, {r['bedrooms']} bed, {r['bathrooms']} bath, currently {r['status'].lower().replace('_', ' ')}."
                    )
                else:
                    docs = [r for r in results.get("search_documents", []) if r.get("ok") and r.get("results")]
                    parts.append(
                        docs[-1]["results"][0]["text"]
                        if docs
                        else "I don't have that information. Let me bring in the team."
                    )
                    if not docs:
                        status = "HANDED_OFF"
            elif kind == "ACCESS_QUESTION":
                rs = [r for r in results.get("get_access_info", []) if r.get("ok")]
                if rs:
                    parts.append(rs[-1]["access_info"] or "Our agent will meet you at the property.")
                    parts.append(
                        f"Access code: {rs[-1]['secret']}"
                        if rs[-1].get("secret")
                        else "Access codes are shared once the viewing is confirmed."
                    )
            elif kind == "VIEWING_REQUEST":
                rs = results.get("request_viewing", [])
                if rs and rs[-1].get("ok"):
                    parts.append("I've asked our team for viewing times and will come back to you shortly.")
                elif rs:
                    code = rs[-1].get("error_code")
                    parts.append(
                        "May I have your name so I can arrange the viewing?"
                        if code == "NAME_REQUIRED"
                        else rs[-1].get("message", "I couldn't arrange that.")
                    )
                    status = "ASKED_CLARIFICATION" if code == "NAME_REQUIRED" else "DONE"
                    if code != "NAME_REQUIRED":
                        status = "ASKED_CLARIFICATION"
                        parts[-1] += " Would you like to try something else?"
                else:
                    parts.append("Which listing would you like to visit?")
                    status = "ASKED_CLARIFICATION"
            elif kind == "CONFIRMATION":
                rs = results.get("answer_confirmation", [])
                if rs and rs[-1].get("ok"):
                    parts.append("Wonderful, that's all set.")
                else:
                    parts.append("Just to be sure, shall I confirm it? Please reply YES or tell me what to change.")
                    status = "ASKED_CLARIFICATION"
            elif kind == "OFFER_RESPONSE":
                rs = results.get("respond_to_offer", [])
                if rs and rs[-1].get("ok"):
                    parts.append("Thanks, noted." if rs[-1].get("status") == "AWAITING_STAFF" else "Great choice.")
                else:
                    parts.append((rs[-1].get("message") if rs else None) or "Which time suits you?")
                    status = "ASKED_CLARIFICATION"
            elif kind == "CANCEL_OR_RESCHEDULE":
                rs = results.get("cancel_viewing", [])
                parts.append(
                    "I've cancelled that viewing. Let me know if you'd like another time."
                    if rs and rs[-1].get("ok")
                    else "Which viewing would you like to cancel?"
                )
                status = "DONE" if rs and rs[-1].get("ok") else "ASKED_CLARIFICATION"
            elif kind == "LEAD_INFO":
                rs = results.get("update_lead", [])
                if rs and not rs[-1].get("ok") and rs[-1].get("error_code") == "BUDGET_IMPLAUSIBLE":
                    parts.append("Just to check, what price range did you mean?")
                    status = "ASKED_CLARIFICATION"
                else:
                    parts.append("Thanks, I've noted that.")
            elif kind == "VIEWING_STATUS_QUESTION":
                rs = [r for r in results.get("get_viewing_status", []) if r.get("ok")]
                parts.append(
                    "Here's where things stand: "
                    + "; ".join(
                        r.get("summary") or r["status"].lower().replace("_", " ")
                        for r in (rs[-1]["requests"] if rs else [])
                    )
                    if rs and rs[-1]["requests"]
                    else "You have no viewing requests yet."
                )
            elif kind == "STAFF_CONTACT_QUESTION":
                rs = [r for r in results.get("get_staff_contact", []) if r.get("ok")]
                if rs:
                    bits = [rs[-1]["name"]] + [rs[-1][k] for k in ("phone", "email") if rs[-1].get(k)]
                    parts.append("You'll be looked after by " + ", ".join(bits) + ".")
                else:
                    parts.append("The team will share who is handling your visit shortly.")
            elif kind in {"HUMAN_REQUEST", "COMPLAINT", "OUT_OF_SCOPE"}:
                status = "HANDED_OFF"
                parts.append("Thank you for telling me.")
            elif kind == "GREETING_OR_SMALLTALK":
                parts.append("Hello! I can help you find a home and arrange viewings. What are you looking for?")
            elif kind == "UNCLEAR":
                parts.append("Sorry, I didn't quite catch that. Could you tell me a bit more about what you need?")
                status = "ASKED_CLARIFICATION"
            dispositions.append({"intent": kind, "status": status, "target": target})
        asks_for: list[str] = []
        handoffs = {"HUMAN_REQUEST", "COMPLAINT", "OUT_OF_SCOPE"}
        if (
            "send_qualification_form" in names
            and not any(k in handoffs for k, _ in intents)
            and "send_qualification_form" not in results
        ):
            return LLMResponse(tool_calls=[_tc("send_qualification_form")], model="heuristic")
        return self._wrap(parts, dispositions, asks_for)

    def _wrap(self, parts: list[str], dispositions: list[dict[str, Any]], asks_for: list[str]) -> LLMResponse:
        messages = ["\n".join(parts)] if parts else []
        return LLMResponse(
            tool_calls=[_tc("final_answer", messages=messages[:3], dispositions=dispositions, asks_for=asks_for)],
            model="heuristic",
        )

    # -- staff assistant (offline demo mode) -----------------------------------------------------------

    def _staff_mode(self, request: LLMRequest) -> LLMResponse:
        last_tool = next((json.loads(m["content"]) for m in reversed(request.messages) if m["role"] == "tool"), None)
        asked = next((m["content"] for m in reversed(request.messages) if m["role"] == "user"), "").lower()
        if last_tool is None and re.search(r"need|attention|waiting|urgent|todo|to do", asked):
            return LLMResponse(tool_calls=[_tc("list_attention")], model="heuristic")
        if last_tool and "conversations" in last_tool and "count" in last_tool:
            rows = last_tool["conversations"]
            text = (
                "Nothing needs you right now."
                if not rows
                else "Needs you: "
                + "; ".join(
                    f"{r['lead']} ({'wants a human' if r['status'] == 'AWAITING_HUMAN' else 'waiting for viewing times'})"
                    for r in rows
                )
                + "."
            )
        else:
            text = (
                "I'm running in offline demo mode, so I can only list what needs you. Connect a real model to do more."
            )
        return LLMResponse(tool_calls=[_tc("final_answer", messages=[text])], model="heuristic")

    # -- confirmation classifier ------------------------------------------------------------

    def _classify(self, request: LLMRequest) -> str:
        message = _between(request.messages[0]["content"], "<lead_message>", "</lead_message>").strip()
        if not message:
            return json.dumps({"decision": "UNCERTAIN", "quote": ""})
        yes = YES.search(message)
        if CONDITIONAL.search(message) or (NO.search(message) and not yes):
            return json.dumps(
                {"decision": "DOES_NOT_ACCEPT" if NO.search(message) else "UNCERTAIN", "quote": message[:60]}
            )
        if yes and not NO.search(message):
            return json.dumps({"decision": "ACCEPTS", "quote": yes.group(0)})
        return json.dumps({"decision": "UNCERTAIN", "quote": ""})
