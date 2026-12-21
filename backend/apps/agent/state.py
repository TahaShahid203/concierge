"""Builds the ContextInput from database rows. The only place that reads Django models for prompts."""

from __future__ import annotations

import datetime as dt
from typing import Any

from django.conf import settings

from apps.agent.domain.context import ContextInput, HistoryLine, RequestItem, ShortlistItem, StateBlock
from apps.conversations import services as conv
from apps.conversations.domain.enums import ConversationStatus, Direction, Sender
from apps.conversations.models import Conversation, Message
from apps.core.domain.money import format_money
from apps.core.domain.timefmt import to_local
from apps.core.models import AgencySettings
from apps.people import services as people
from apps.people.domain.qualification import known_fields
from apps.viewings import services as viewings
from apps.viewings.domain.enums import OPEN_REQUEST_STATUSES

HISTORY_MESSAGES = 30
MAX_ASKS_PER_FIELD = 2
LAST_ASKED_KEY = "_last_turn_asked"


def unhandled_batch(conversation: Conversation) -> list[Message]:
    return list(
        Message.objects.filter(
            conversation=conversation, direction=Direction.INBOUND, handled_by_run__isnull=True, gate_outcome=""
        ).order_by("created_at", "id")[: settings.AGENT["MAX_BATCH_MESSAGES"]]
    )


def _label(message: Message, tz: str) -> str:
    return f"{to_local(message.created_at, tz):%H:%M}"


def askable_fields(lead: Any, missing: list[str]) -> list[str]:
    last = set(lead.asked_counts.get(LAST_ASKED_KEY, []))
    return [f for f in missing if lead.asked_counts.get(f, 0) < MAX_ASKS_PER_FIELD and f not in last]


def build_state(conversation: Conversation, tz: str, now: dt.datetime) -> tuple[StateBlock, dict[str, Any]]:
    lead = conversation.lead
    facts = people.lead_facts(lead)
    missing = people.still_missing(lead)
    rows = conv.shortlist(conversation)
    handles = {r.listing_id: r.handle for r in rows}
    requests = []
    cancellable = False
    for r in viewings.lead_requests(lead):
        info = viewings.describe_request(r)
        requests.append(
            RequestItem(
                ref=f"R{r.pk}",
                listing_handle=handles.get(r.listing_id),
                listing_ref=f"L{handles[r.listing_id]}" if r.listing_id in handles else r.listing.ref,
                status=r.status,
                offered_times=info.get("offered_times", []),
                summary=info.get("summary", "") or info.get("time", ""),
            )
        )
        cancellable = cancellable or r.status in ("CONFIRMED", *[s.value for s in OPEN_REQUEST_STATUSES])
    pending = [f"R{r.pk}" for r in viewings.pending_confirmations(conversation)]
    open_handoff = conv.open_handoff(conversation)
    has_offers = any(r.status == "OFFERS_SENT" for r in requests)
    askable = askable_fields(lead, missing)
    form_eligible = (
        len(missing) >= 2
        and lead.form_sent_at is None
        and not pending
        and not has_offers
        and open_handoff is None
        and conversation.status == ConversationStatus.BOT_ACTIVE
        and settings.CHANNEL in {"SIMULATOR", "TWILIO_WHATSAPP"}
    )
    state = StateBlock(
        now_local=f"{to_local(now, tz):%a %Y-%m-%d %H:%M}",
        timezone=tz,
        lead_first_name=(lead.name.split() or [""])[0],
        known={k: _fmt(k, facts, lead) for k in known_fields(facts)},
        missing=missing,
        askable=askable,
        declined=sorted(lead.declined_fields),
        stale=people.facts_are_stale(lead),
        qualification=lead.qualification,
        form_eligible=form_eligible,
        shortlist=[ShortlistItem(r.handle, r.listing.ref, r.listing.title, r.status) for r in rows],
        requests=requests,
        pending_confirmations=pending,
        has_confirmed_booking=any(r.status == "CONFIRMED" for r in requests),
        has_cancellable=cancellable,
        has_active_instruction=bool(conv.active_instructions(conversation, now)),
    )
    return state, {"form_eligible": form_eligible}


def _fmt(key: str, facts: Any, lead: Any) -> str:
    if key == "budget_max":
        return format_money(lead.budget_max or 0)
    value = getattr(facts, key)
    return ", ".join(value) if isinstance(value, tuple) else str(value)


def build_input(
    conversation: Conversation, batch: list[Message], now: dt.datetime, *, staff_run: bool
) -> tuple[ContextInput, list[Any]]:
    agency = AgencySettings.load()
    tz = agency.timezone
    state, _ = build_state(conversation, tz, now)
    batch_ids = {m.pk for m in batch}
    history_qs = (
        Message.objects.filter(conversation=conversation)
        .exclude(pk__in=batch_ids)
        .exclude(gate_outcome__in=["OPT_OUT", "OPT_IN"])
        .order_by("-created_at", "-id")[:HISTORY_MESSAGES]
    )
    history = [
        HistoryLine(Sender(m.sender).value, m.body, _label(m, tz))
        for m in reversed(list(history_qs))
        if m.sender != Sender.SYSTEM
    ]
    instructions = conv.active_instructions(conversation, now)
    summary = conv.latest_summary(conversation)
    return ContextInput(
        agency_name=agency.agency_name,
        tone=agency.tone,
        state=state,
        summary=summary.text if summary else "",
        instructions=[i.text for i in instructions],
        history=history,
        new_batch=[HistoryLine("LEAD", m.body, _label(m, tz)) for m in batch],
        history_token_budget=settings.AGENT["HISTORY_TOKEN_BUDGET"],
        max_message_chars=settings.AGENT["MAX_MESSAGE_CHARS_IN_PROMPT"],
        staff_instruction_run=staff_run,
    ), instructions
