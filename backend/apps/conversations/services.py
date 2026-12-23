"""Conversation operations. Views, tools and tasks call these; they never touch state rules directly."""

from __future__ import annotations

import datetime as dt
from typing import Any

from django.conf import settings
from django.db import transaction
from django.db.models import F
from django.utils import timezone

from apps.catalog.models import Listing
from apps.conversations.domain.enums import (
    ContentType,
    ConversationStatus,
    Direction,
    HandoffCategory,
    HandoffRaisedBy,
    InstructionStatus,
    MessageStatus,
    Sender,
    ShortlistStatus,
    SummarySource,
)
from apps.conversations.domain.handoff_rules import compute_priority, validate_parts
from apps.conversations.domain.state import assert_transition
from apps.conversations.models import (
    Conversation,
    ConversationListing,
    ConversationSummary,
    Handoff,
    Message,
    StaffInstruction,
)
from apps.core.models import AgencySettings
from apps.core.services import write_audit
from apps.people.models import Lead
from apps.realtime.events import conversation_group, publish


def _preview(text: str) -> str:
    return " ".join(text.split())[:150]


def get_or_create_conversation(lead: Lead) -> tuple[Conversation, bool]:
    return Conversation.objects.get_or_create(lead=lead, channel="WHATSAPP")


@transaction.atomic
def record_inbound(
    conversation: Conversation,
    body: str,
    *,
    provider_message_id: str | None,
    received_at: dt.datetime,
    content_type: str = ContentType.TEXT,
    payload: dict[str, Any] | None = None,
    reply_to: Message | None = None,
) -> Message:
    conversation = Conversation.all_objects.select_for_update().get(pk=conversation.pk)
    message = Message.objects.create(
        conversation=conversation,
        direction=Direction.INBOUND,
        sender=Sender.LEAD,
        content_type=content_type,
        payload=payload,
        body=body,
        provider_message_id=provider_message_id,
        reply_to=reply_to,
        status=MessageStatus.RECEIVED,
        created_at=received_at,
    )
    quiet = timezone.now() + dt.timedelta(seconds=settings.AGENT["QUIET_PERIOD_SECONDS"])
    first_unhandled = (
        Message.objects.filter(conversation=conversation, direction=Direction.INBOUND, handled_by_run__isnull=True)
        .order_by("created_at")
        .values_list("created_at", flat=True)
        .first()
    ) or received_at
    cap = first_unhandled + dt.timedelta(seconds=settings.AGENT["MAX_HOLD_SECONDS"])
    conversation.turn_due_at = min(quiet, cap)
    conversation.message_count = F("message_count") + 1
    conversation.unread_count = F("unread_count") + 1
    conversation.last_message_at = received_at
    conversation.last_message_preview = _preview(body)
    conversation.last_inbound_at = received_at
    if conversation.status == ConversationStatus.CLOSED:
        conversation.status = ConversationStatus.BOT_ACTIVE
        conversation.closed_at = None
    conversation.save()
    publish("message.created", {"conversation_id": conversation.pk, "message_id": message.pk})
    publish(
        "message.created",
        {"conversation_id": conversation.pk, "message_id": message.pk},
        [conversation_group(conversation.pk)],
    )
    return message


def agency_name() -> str:
    return AgencySettings.load().agency_name


def _is_first_bot_message(conversation: Conversation) -> bool:
    return not Message.objects.filter(
        conversation=conversation, direction=Direction.OUTBOUND, sender=Sender.BOT
    ).exists()


@transaction.atomic
def create_outbound(
    conversation: Conversation,
    body: str,
    *,
    sender: str = Sender.BOT,
    produced_by_run: Any = None,
    content_type: str = ContentType.TEXT,
    payload: dict[str, Any] | None = None,
    is_system_notice: bool = False,
    send: bool = True,
    paced: bool = True,
) -> Message:
    """Queue an outgoing message (PENDING). The first bot message gets the identity line and STOP footer."""
    if sender == Sender.BOT and not is_system_notice and _is_first_bot_message(conversation):
        body = (
            f"Hi! I'm the {agency_name()} virtual assistant (a human team supports me). {body}\n\n"
            "Reply STOP at any time to opt out."
        )
    message = Message.objects.create(
        conversation=conversation,
        direction=Direction.OUTBOUND,
        sender=sender,
        content_type=content_type,
        payload=payload,
        body=body,
        status=MessageStatus.PENDING,
        produced_by_run=produced_by_run,
        created_at=timezone.now(),
    )
    Conversation.all_objects.filter(pk=conversation.pk).update(
        message_count=F("message_count") + 1,
        last_message_at=message.created_at,
        last_message_preview=_preview(body),
    )
    publish("message.created", {"conversation_id": conversation.pk, "message_id": message.pk})
    publish(
        "message.created",
        {"conversation_id": conversation.pk, "message_id": message.pk},
        [conversation_group(conversation.pk)],
    )
    if send:
        from apps.conversations.tasks import schedule_send

        transaction.on_commit(lambda: schedule_send(message.pk, message.body, paced=paced))
    return message


# --- status changes --------------------------------------------------------------------------


def _set_status(conversation: Conversation, target: ConversationStatus, **fields: Any) -> None:
    assert_transition(conversation.status, target)
    conversation.status = target
    for key, value in fields.items():
        setattr(conversation, key, value)
    conversation.save()
    publish("conversation.updated", {"conversation_id": conversation.pk, "status": target.value})


@transaction.atomic
def take_over(conversation: Conversation, staff: Any) -> Conversation:
    """Atomic claim: only the first caller wins; a second staff member gets a clear error."""
    locked = Conversation.all_objects.select_for_update().get(pk=conversation.pk)
    if locked.status == ConversationStatus.HUMAN_ACTIVE and locked.assigned_to_id != staff.pk:
        raise ValueError(f"Already taken over by {locked.assigned_to}")
    if locked.status == ConversationStatus.BOT_ACTIVE:
        create_handoff(
            locked,
            HandoffCategory.STAFF_TAKEOVER,
            HandoffRaisedBy.STAFF,
            lead_wants="Staff paused the bot to handle this conversation personally.",
            already_done="The bot handled earlier messages before the takeover.",
            human_must_do=f"{staff} continues the conversation directly with the lead.",
            staff=staff,
        )
        locked.refresh_from_db()
    if locked.status == ConversationStatus.HUMAN_ACTIVE:
        return locked
    _set_status(locked, ConversationStatus.HUMAN_ACTIVE, assigned_to=staff, unread_count=0)
    write_audit(staff, "UPDATE", "Conversation", locked.pk, {"status": "HUMAN_ACTIVE"})
    return locked


@transaction.atomic
def hand_back(conversation: Conversation, staff: Any, note: str = "") -> Conversation:
    locked = Conversation.all_objects.select_for_update().get(pk=conversation.pk)
    handoff = open_handoff(locked)
    if handoff:
        resolve_handoff(handoff, staff, note or "Handed back to the bot.")
    _set_status(locked, ConversationStatus.BOT_ACTIVE, assigned_to=None)
    write_audit(staff, "UPDATE", "Conversation", locked.pk, {"status": "BOT_ACTIVE"})
    return locked


@transaction.atomic
def close_conversation(conversation: Conversation, staff: Any = None) -> Conversation:
    locked = Conversation.all_objects.select_for_update().get(pk=conversation.pk)
    handoff = open_handoff(locked)
    if handoff:
        resolve_handoff(handoff, staff, "Conversation closed.")
    _set_status(locked, ConversationStatus.CLOSED, closed_at=timezone.now(), assigned_to=None, turn_due_at=None)
    write_audit(staff, "UPDATE", "Conversation", locked.pk, {"status": "CLOSED"})
    return locked


def mark_read(conversation: Conversation) -> None:
    Conversation.all_objects.filter(pk=conversation.pk).update(unread_count=0)
    publish("conversation.updated", {"conversation_id": conversation.pk})


# --- handoff ---------------------------------------------------------------------------------


def open_handoff(conversation: Conversation) -> Handoff | None:
    return Handoff.objects.filter(conversation=conversation, resolved_at__isnull=True).first()


@transaction.atomic
def create_handoff(
    conversation: Conversation,
    category: HandoffCategory,
    raised_by: HandoffRaisedBy,
    *,
    lead_wants: str,
    already_done: str,
    human_must_do: str,
    context: dict[str, Any] | None = None,
    lead_text: str = "",
    staff: Any = None,
    validate: bool = True,
) -> Handoff:
    """Open a handoff, or add to the one already open (never duplicates). The bot goes silent."""
    existing = open_handoff(conversation)
    if existing:
        existing.human_must_do = f"{existing.human_must_do}\n+ {human_must_do}"[:2000]
        existing.context = {**existing.context, **(context or {})}
        existing.save()
        publish("handoff.created", {"conversation_id": conversation.pk, "handoff_id": existing.pk})
        return existing
    if validate:
        validate_parts(lead_wants, already_done, human_must_do)
    now = timezone.now()
    bookings = list(_booking_starts(conversation.lead_id))
    handoff = Handoff.objects.create(
        conversation=conversation,
        category=category,
        raised_by=raised_by,
        priority=compute_priority(category, lead_text, now, bookings),
        lead_wants=lead_wants,
        already_done=already_done,
        human_must_do=human_must_do,
        context=context or {},
        due_at=now + dt.timedelta(minutes=AgencySettings.load().handoff_due_minutes),
    )
    conversation = Conversation.all_objects.select_for_update().get(pk=conversation.pk)
    if conversation.status == ConversationStatus.BOT_ACTIVE:
        _set_status(conversation, ConversationStatus.AWAITING_HUMAN)
    publish("handoff.created", {"conversation_id": conversation.pk, "handoff_id": handoff.pk})
    return handoff


def _booking_starts(lead_id: int) -> list[dt.datetime]:
    from apps.viewings.models import Booking

    return list(
        Booking.objects.filter(lead_id=lead_id, status="CONFIRMED").values_list("viewing__starts_at", flat=True)
    )


@transaction.atomic
def resolve_handoff(handoff: Handoff, staff: Any, note: str) -> Handoff:
    handoff.resolved_at = timezone.now()
    handoff.resolved_by = staff if getattr(staff, "pk", None) else None
    handoff.resolution_note = note
    handoff.save()
    publish("handoff.created", {"conversation_id": handoff.conversation_id, "handoff_id": handoff.pk})
    return handoff


# --- shortlist ---------------------------------------------------------------------------------


@transaction.atomic
def assign_handle(conversation: Conversation, listing: Listing, message: Message | None = None) -> ConversationListing:
    existing = ConversationListing.objects.filter(conversation=conversation, listing=listing).first()
    if existing:
        if message:
            existing.last_mentioned_message = message
            existing.save(update_fields=["last_mentioned_message"])
        return existing
    last = (
        ConversationListing.objects.filter(conversation=conversation)
        .order_by("-handle")
        .values_list("handle", flat=True)
        .first()
    ) or 0
    return ConversationListing.objects.create(
        conversation=conversation,
        listing=listing,
        handle=last + 1,
        status=ShortlistStatus.PITCHED,
        first_pitched_message=message,
        last_mentioned_message=message,
    )


def shortlist(conversation: Conversation) -> list[ConversationListing]:
    return list(
        ConversationListing.objects.filter(conversation=conversation)
        .select_related("listing", "listing__area")
        .order_by("handle")
    )


def set_shortlist_status(conversation: Conversation, listing: Listing, status: ShortlistStatus) -> None:
    ConversationListing.objects.filter(conversation=conversation, listing=listing).update(status=status)


# --- staff instructions & summaries --------------------------------------------------------------


@transaction.atomic
def create_instruction(
    conversation: Conversation,
    staff: Any,
    text: str,
    *,
    grant_secret_for: list[Listing] | None = None,
    expires_at: dt.datetime | None = None,
) -> StaffInstruction:
    text = text.strip()
    if not text or len(text) > 500:
        raise ValueError("An instruction must be 1-500 characters")
    active = StaffInstruction.objects.filter(conversation=conversation, status=InstructionStatus.ACTIVE).count()
    if active >= 5:
        raise ValueError("At most 5 active instructions per conversation; revoke one first")
    instruction = StaffInstruction.objects.create(
        conversation=conversation, staff=staff, text=text, expires_at=expires_at
    )
    if grant_secret_for:
        instruction.access_secret_listings.set(grant_secret_for)
    write_audit(staff, "CREATE", "StaffInstruction", instruction.pk, {"text": text})
    publish("conversation.updated", {"conversation_id": conversation.pk})
    return instruction


@transaction.atomic
def revoke_instruction(instruction: StaffInstruction, staff: Any) -> StaffInstruction:
    """Never deleted: revoking keeps the audit trail."""
    instruction.status = InstructionStatus.REVOKED
    instruction.revoked_at = timezone.now()
    instruction.revoked_by = staff
    instruction.save()
    write_audit(staff, "UPDATE", "StaffInstruction", instruction.pk, {"status": "REVOKED"})
    publish("conversation.updated", {"conversation_id": instruction.conversation_id})
    return instruction


@transaction.atomic
def edit_instruction(instruction: StaffInstruction, staff: Any, new_text: str) -> StaffInstruction:
    """Editing creates a new instruction and marks the old one SUPERSEDED."""
    instruction.status = InstructionStatus.SUPERSEDED
    instruction.save(update_fields=["status"])
    grants = list(instruction.access_secret_listings.all())
    return create_instruction(instruction.conversation, staff, new_text, grant_secret_for=grants)


def active_instructions(conversation: Conversation, now: dt.datetime | None = None) -> list[StaffInstruction]:
    now = now or timezone.now()
    StaffInstruction.objects.filter(
        conversation=conversation, status=InstructionStatus.ACTIVE, expires_at__lt=now
    ).update(status=InstructionStatus.EXPIRED)
    return list(
        StaffInstruction.objects.filter(conversation=conversation, status=InstructionStatus.ACTIVE).order_by("id")
    )


def latest_summary(conversation: Conversation) -> ConversationSummary | None:
    return ConversationSummary.objects.filter(conversation=conversation).order_by("-id").first()


def add_summary(
    conversation: Conversation,
    text: str,
    through_message: Message | None,
    *,
    source: str = SummarySource.MODEL,
    model: str = "",
    prompt_version: str = "",
    staff: Any = None,
) -> ConversationSummary:
    summary = ConversationSummary.objects.create(
        conversation=conversation,
        text=text,
        through_message=through_message,
        source=source,
        model=model,
        prompt_version=prompt_version,
        created_by=staff,
    )
    publish("conversation.updated", {"conversation_id": conversation.pk})
    return summary


@transaction.atomic
def staff_send(conversation: Conversation, staff: Any, text: str) -> Message:
    """A staff message to the lead. Sending takes over from the assistant if the staff member does not yet own the chat."""
    conversation = Conversation.all_objects.get(pk=conversation.pk)
    if conversation.lead.deleted_at is not None:
        raise ValueError("This lead was deleted, so the chat is read-only.")
    if conversation.status != ConversationStatus.HUMAN_ACTIVE or conversation.assigned_to_id != staff.pk:
        conversation = take_over(conversation, staff)
    return create_outbound(conversation, text, sender=Sender.STAFF, is_system_notice=True, paced=False)


OUTREACH_GOAL = (
    "Open the conversation: greet the lead and say you are reaching out from the agency, then ask what kind of home they want. "
    "They did not write first, so do not thank them for contacting us. Your introduction line is added automatically, so do not add your own."
)


@transaction.atomic
def start_outreach(staff: Any, phone: str, *, name: str = "", message: str = "") -> tuple[Conversation, Lead, bool]:
    """Reach out first. The number becomes a lead; a typed opening is sent as the team, otherwise the assistant opens.

    Returns (conversation, lead, assistant_should_run). The assistant stays in charge either way, so it takes over
    when the lead replies. On real WhatsApp a first message outside the 24-hour window needs an approved template.
    """
    from apps.people import services as people

    lead, created = people.get_or_create_lead(phone, name)
    if lead.is_opted_out:
        raise ValueError("This number has opted out. It cannot be messaged.")
    if name and not lead.name:
        lead.name = name[:120]
        lead.save(update_fields=["name"])
    conversation, _ = get_or_create_conversation(lead)
    write_audit(staff, "CREATE" if created else "UPDATE", "Lead", lead.pk, {"outreach": True})
    if message.strip():
        create_outbound(conversation, message.strip(), sender=Sender.STAFF, is_system_notice=True, paced=False)
        return conversation, lead, False
    goal = OUTREACH_GOAL + (f" Their name is {lead.name}." if lead.name else "")
    create_instruction(conversation, staff, goal)
    return conversation, lead, True
