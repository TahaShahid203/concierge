"""Inbound pipeline: from a verified webhook receipt to a stored message and (maybe) an agent turn."""

from __future__ import annotations

import datetime as dt
from typing import Any

import structlog
from django.conf import settings
from django.db import IntegrityError, OperationalError, connections, transaction
from django.utils import timezone

from apps.conversations import services as conv
from apps.conversations.domain.enums import (
    ContentType,
    ConversationStatus,
    Direction,
    HandoffCategory,
    HandoffRaisedBy,
    Sender,
)
from apps.conversations.forms import QUALIFICATION_FORM_ID, describe_submission
from apps.conversations.models import Conversation, Message
from apps.ingest.domain.enums import InboundEventStatus, Provider
from apps.ingest.domain.optout import classify_keyword
from apps.ingest.models import InboundEvent
from apps.people import services as people
from apps.people.domain.enums import ConsentEventType
from apps.people.models import Lead

log = structlog.get_logger()

OPT_OUT_REPLY = "You've been unsubscribed and won't receive more messages. Reply START to subscribe again."
OPT_IN_REPLY = "You're subscribed again. How can I help?"
MEDIA_REPLY = "I can only read text messages for now. Could you type your question?"
MEDIA_REPEAT_LIMIT = 3


def receive(provider: Provider, event_id: str, payload: dict[str, Any]) -> tuple[InboundEvent, bool]:
    """Store the receipt. A duplicate event id is ignored (idempotency by unique constraint).

    Retries on a broken connection: right after a database restart the pool can hand out several dead
    connections, and an acknowledged webhook is worth a couple more tries."""
    for attempt in range(4):
        try:
            return _receive(provider, event_id, payload)
        except OperationalError:
            connections.close_all()  # a broken connection is discarded by the pool on return
            if attempt == 3:
                raise
    raise AssertionError("unreachable")


def _receive(provider: Provider, event_id: str, payload: dict[str, Any]) -> tuple[InboundEvent, bool]:
    try:
        with transaction.atomic():
            event = InboundEvent.objects.create(provider=provider, provider_event_id=event_id, payload=payload)
        return event, True
    except IntegrityError:
        return InboundEvent.objects.get(provider=provider, provider_event_id=event_id), False


def _media_content(payload: dict[str, Any]) -> bool:
    return int(payload.get("NumMedia", "0") or 0) > 0 and not (payload.get("Body") or "").strip()


def _gate(message: Message, outcome: str) -> None:
    Message.objects.filter(pk=message.pk).update(gate_outcome=outcome)


def _reply_fixed(conversation: Conversation, text: str, *, allow_opted_out: bool = False) -> None:
    payload = {"allow_opted_out": True} if allow_opted_out else None
    conv.create_outbound(conversation, text, is_system_notice=True, payload=payload, paced=False)


def process_event(event: InboundEvent) -> Message | None:
    """Gate rules (no LLM). Safe to run twice for the same event."""
    payload = event.payload
    lead, _ = people.get_or_create_lead(payload["From"], payload.get("ProfileName", ""))
    conversation, _ = conv.get_or_create_conversation(lead)
    sid = payload.get("MessageSid") or event.provider_event_id

    existing = Message.objects.filter(provider_message_id=sid).first()
    if existing:
        return existing

    reply_to = None
    if payload.get("OriginalRepliedMessageSid"):
        reply_to = Message.objects.filter(provider_message_id=payload["OriginalRepliedMessageSid"]).first()

    body = (payload.get("Body") or "").strip()
    content_type, form_payload = ContentType.TEXT, None
    form = payload.get("FormResponse")
    if form and form.get("form_id") == QUALIFICATION_FORM_ID:
        content_type, form_payload = ContentType.FORM_RESPONSE, form.get("values", {})
        body = describe_submission(form_payload)
    elif _media_content(payload):
        content_type, body = ContentType.UNSUPPORTED_MEDIA, f"[{payload.get('MediaContentType0', 'media')}]"

    was_opted_out = lead.is_opted_out
    message = conv.record_inbound(
        conversation,
        body,
        provider_message_id=sid,
        received_at=event.received_at,
        content_type=content_type,
        payload=form_payload,
        reply_to=reply_to,
    )
    conversation.refresh_from_db()

    keyword = classify_keyword(body) if content_type == ContentType.TEXT else None
    if keyword:
        event_type, word = keyword
        people.record_consent(lead.phone_number, event_type, word, message)
        _gate(message, "OPT_OUT" if event_type == ConsentEventType.OPT_OUT else "OPT_IN")
        _reply_fixed(
            conversation,
            OPT_OUT_REPLY if event_type == ConsentEventType.OPT_OUT else OPT_IN_REPLY,
            allow_opted_out=True,
        )
        return message

    if was_opted_out:
        _gate(message, "OPTED_OUT")  # stored for staff, never answered
        return message

    if _flooded(conversation):
        _gate(message, "THROTTLED")
        conv.create_handoff(
            conversation,
            HandoffCategory.FLOOD_THROTTLED,
            HandoffRaisedBy.SYSTEM,
            lead_wants="Unknown: the lead sent messages faster than the bot accepts.",
            already_done=f"Throttled after more than {settings.AGENT['FLOOD_MESSAGES_PER_MINUTE']} messages in a minute.",
            human_must_do="Check whether this is spam; reply manually or close the conversation.",
            validate=False,
        )
        return message

    if content_type == ContentType.UNSUPPORTED_MEDIA:
        _gate(message, "MEDIA")
        recent = Message.objects.filter(
            conversation=conversation,
            content_type=ContentType.UNSUPPORTED_MEDIA,
            created_at__gte=timezone.now() - dt.timedelta(hours=24),
        ).count()
        if recent >= MEDIA_REPEAT_LIMIT and conversation.status == ConversationStatus.BOT_ACTIVE:
            conv.create_handoff(
                conversation,
                HandoffCategory.UNSUPPORTED_CONTENT,
                HandoffRaisedBy.SYSTEM,
                lead_wants="Unknown: the lead keeps sending images or voice notes without text.",
                already_done=f"Asked {recent - 1} times for a text message.",
                human_must_do="Open the conversation and read the media; reply to the lead directly.",
                validate=False,
            )
        elif conversation.status == ConversationStatus.BOT_ACTIVE:
            _reply_fixed(conversation, MEDIA_REPLY)
        return message

    if conversation.status in (ConversationStatus.AWAITING_HUMAN, ConversationStatus.HUMAN_ACTIVE):
        _gate(message, "HUMAN_OWNS")
        from apps.realtime.events import publish

        publish("conversation.updated", {"conversation_id": conversation.pk, "unread": True})
        return message

    if content_type == ContentType.FORM_RESPONSE:
        _apply_form(lead, form_payload or {})
    return message


def _flooded(conversation: Conversation) -> bool:
    since = timezone.now() - dt.timedelta(seconds=60)
    count = Message.objects.filter(
        conversation=conversation, direction=Direction.INBOUND, created_at__gte=since
    ).count()
    return bool(count > settings.AGENT["FLOOD_MESSAGES_PER_MINUTE"])


def _apply_form(lead: Lead, values: dict[str, Any]) -> None:
    """Structured user input: validate and apply before the model runs. Skipped fields = declined."""
    fields = {
        "budget_max": values.get("budget_max"),
        "bedrooms_min": values.get("bedrooms_min"),
        "areas": values.get("areas") or None,
        "timeline": values.get("timeline") or None,
    }
    declined = [name if name != "areas" else "areas_wanted" for name, v in fields.items() if v in (None, "", [])]
    for name, value in fields.items():
        if value in (None, "", []):
            continue
        try:
            kwargs: dict[str, Any] = {name: int(value) if name in {"budget_max", "bedrooms_min"} else value}
            people.apply_lead_update(lead, **kwargs)
        except people.LeadUpdateRejected as exc:
            log.info("form_field_rejected", field=name, code=exc.code)
            declined.append("budget_max" if name == "budget_max" else name)
    if declined:
        people.apply_lead_update(lead, declined=declined)


def next_turn_countdown(conversation: Conversation) -> float:
    if conversation.turn_due_at is None:
        return 0
    return max((conversation.turn_due_at - timezone.now()).total_seconds(), 0)


def mark_event(
    event: InboundEvent, status: InboundEventStatus, message: Message | None = None, error: str = ""
) -> None:
    event.status = status
    event.last_error = error[:2000]
    if message is not None:
        event.message = message
    if status == InboundEventStatus.PROCESSED:
        event.processed_at = timezone.now()
    event.save()


def sender_for(message: Message) -> Sender:
    return Sender(message.sender)
