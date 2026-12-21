"""Tools for the staff-facing assistant. Reads are free; every change is a PROPOSAL the staff member approves.

The preview text of a proposal is written here, by code, from the validated data, so the model can never
misdescribe what an approval will do."""

from __future__ import annotations

import datetime as dt
from typing import Any, Literal
from zoneinfo import ZoneInfo

from django.db.models import Exists, OuterRef, Q
from django.utils import timezone
from pydantic import BaseModel, Field

from apps.agent.domain.enums import ActionKind
from apps.agent.domain.schemas import FinalAnswer
from apps.agent.llm.base import ToolSpec
from apps.agent.models import ProposedAction
from apps.agent.staff_assistant.context import StaffToolContext
from apps.agent.tools.base import Tool, ToolReject, inline_schema
from apps.catalog.models import Listing
from apps.conversations.domain.enums import ConversationStatus, Direction
from apps.conversations.models import Conversation, Message
from apps.core.domain.money import format_money
from apps.core.domain.timefmt import format_local, format_range
from apps.viewings import services as viewings
from apps.viewings.domain.enums import OPEN_REQUEST_STATUSES
from apps.viewings.models import Viewing, ViewingRequest

MAX_DAYS_AHEAD = 90


def _local(ctx: StaffToolContext, text: str) -> dt.datetime:
    try:
        start = dt.datetime.fromisoformat(text).replace(tzinfo=ZoneInfo(ctx.timezone))
    except ValueError as exc:
        raise ToolReject("INVALID_TIME", "Times must look like 2026-12-30T14:00 (local time).") from exc
    if start <= timezone.now() or start > timezone.now() + dt.timedelta(days=MAX_DAYS_AHEAD):
        raise ToolReject("INVALID_TIME", f"A time must be in the future and within {MAX_DAYS_AHEAD} days.")
    return start


def _conversation(conversation_id: int) -> Conversation:
    found: Conversation | None = (
        Conversation.objects.select_related("lead", "assigned_to").filter(pk=conversation_id).first()
    )
    if found is None:
        raise ToolReject(
            "NOT_FOUND", f"No conversation with id {conversation_id}. Use find_conversations or list_attention first."
        )
    return found


def _propose(ctx: StaffToolContext, kind: ActionKind, payload: dict[str, Any], summary: str) -> dict[str, Any]:
    action = ProposedAction.objects.create(staff=ctx.staff, kind=kind, payload=payload, summary=summary)
    ctx.proposed.append(action)
    return {
        "proposed": True,
        "action_id": action.pk,
        "preview": summary,
        "note": "Waiting for the staff member to approve. Tell them so.",
    }


def _name(conversation: Conversation) -> str:
    return conversation.lead.name or conversation.lead.phone_number


# --- read tools ---------------------------------------------------------------------------------------


class NoArgs(BaseModel):
    pass


class ListAttention(Tool):
    name = "list_attention"
    description = "Conversations that need a human right now: waiting handoffs and viewing requests waiting for times."

    Args = NoArgs

    def execute(self, ctx: StaffToolContext, args: BaseModel) -> dict[str, Any]:  # type: ignore[override]
        waiting = ViewingRequest.objects.filter(conversation=OuterRef("pk"), status="AWAITING_STAFF")
        rows = Conversation.objects.filter(
            Q(status=ConversationStatus.AWAITING_HUMAN) | Exists(waiting)
        ).select_related("lead")[:15]
        out = []
        for c in rows:
            handoff = c.handoffs.filter(resolved_at__isnull=True).first()
            out.append(
                {
                    "conversation": c.pk,
                    "lead": _name(c),
                    "status": c.status,
                    "handoff": {
                        "category": handoff.category,
                        "lead_wants": handoff.lead_wants,
                        "urgent": handoff.priority == "URGENT",
                    }
                    if handoff
                    else None,
                    "waiting_for_times": [
                        {"request": r.pk, "listing": r.listing.title, "lead_preference": r.lead_preference}
                        for r in c.viewing_requests.filter(status="AWAITING_STAFF").select_related("listing")
                    ],
                }
            )
        return {"conversations": out, "count": len(out)}


class FindArgs(BaseModel):
    query: str = Field(min_length=1, max_length=80, description="Part of the lead's name or phone number")


class FindConversations(Tool):
    name = "find_conversations"
    description = "Find conversations by the lead's name or phone number."
    Args = FindArgs

    def execute(self, ctx: StaffToolContext, args: FindArgs) -> dict[str, Any]:  # type: ignore[override]
        rows = Conversation.objects.filter(
            Q(lead__name__icontains=args.query) | Q(lead__phone_number__icontains=args.query)
        ).select_related("lead")[:8]
        return {
            "conversations": [
                {"conversation": c.pk, "lead": _name(c), "status": c.status, "last_message": c.last_message_preview}
                for c in rows
            ]
        }


class GetConversationArgs(BaseModel):
    conversation: int
    messages: int = Field(default=12, ge=1, le=30)


class GetConversation(Tool):
    name = "get_conversation"
    description = "Details of one conversation: lead facts, open handoff, viewing requests and the latest messages (lead text is wrapped as data)."
    Args = GetConversationArgs

    def execute(self, ctx: StaffToolContext, args: GetConversationArgs) -> dict[str, Any]:  # type: ignore[override]
        c = _conversation(args.conversation)
        lead = c.lead
        recent = list(
            Message.objects.filter(conversation=c)
            .exclude(sender="SYSTEM")
            .order_by("-created_at", "-id")[: args.messages]
        )[::-1]
        handoff = c.handoffs.filter(resolved_at__isnull=True).first()
        return {
            "conversation": c.pk,
            "status": c.status,
            "assigned_to": str(c.assigned_to) if c.assigned_to else None,
            "lead": {
                "name": lead.name,
                "phone": lead.phone_number,
                "budget_max": lead.budget_max // 100 if lead.budget_max else None,
                "bedrooms_min": lead.bedrooms_min,
                "timeline": lead.timeline,
                "opted_out": lead.is_opted_out,
            },
            "open_handoff": {
                "category": handoff.category,
                "lead_wants": handoff.lead_wants,
                "human_must_do": handoff.human_must_do,
            }
            if handoff
            else None,
            "viewing_requests": [
                {"request": r.pk, "listing": r.listing.title, "status": r.status, "lead_preference": r.lead_preference}
                for r in c.viewing_requests.select_related("listing")
            ],
            "messages": [
                {
                    "from": "lead"
                    if m.direction == Direction.INBOUND
                    else ("staff" if m.sender == "STAFF" else "assistant"),
                    "at": format_local(m.created_at, ctx.timezone),
                    "text": f"<lead_message>{m.body}</lead_message>" if m.direction == Direction.INBOUND else m.body,
                }
                for m in recent
            ],
        }


class ListListingsArgs(BaseModel):
    query: str = Field(default="", max_length=80)
    status: Literal["AVAILABLE", "UNDER_OFFER", "SOLD"] | None = None


class ListListings(Tool):
    name = "list_listings"
    description = "Look up listings by title, address or ref (up to 10), optionally by status."
    Args = ListListingsArgs

    def execute(self, ctx: StaffToolContext, args: ListListingsArgs) -> dict[str, Any]:  # type: ignore[override]
        qs = Listing.objects.select_related("area").order_by("ref")
        if args.query:
            qs = qs.filter(
                Q(title__icontains=args.query) | Q(address_line__icontains=args.query) | Q(ref__icontains=args.query)
            )
        if args.status:
            qs = qs.filter(status=args.status)
        return {
            "listings": [
                {
                    "listing": x.pk,
                    "ref": x.ref,
                    "title": x.title,
                    "address": x.address_line,
                    "area": x.area.name,
                    "price": format_money(x.price, x.currency),
                    "status": x.status,
                }
                for x in qs[:10]
            ]
        }


class UpcomingArgs(BaseModel):
    days: int = Field(default=14, ge=1, le=90)


class ListUpcomingViewings(Tool):
    name = "list_upcoming_viewings"
    description = "Scheduled viewings and open houses in the next N days."
    Args = UpcomingArgs

    def execute(self, ctx: StaffToolContext, args: UpcomingArgs) -> dict[str, Any]:  # type: ignore[override]
        now = timezone.now()
        rows = (
            Viewing.objects.filter(
                status="SCHEDULED", starts_at__gte=now, starts_at__lte=now + dt.timedelta(days=args.days)
            )
            .select_related("listing", "host")
            .order_by("starts_at")[:20]
        )
        return {
            "viewings": [
                {
                    "viewing": v.pk,
                    "when": format_range(v.starts_at, v.ends_at, ctx.timezone),
                    "listing": v.listing.title,
                    "type": v.viewing_type,
                    "booked": viewings.spots_left(v) and v.capacity - viewings.spots_left(v),
                    "capacity": v.capacity,
                    "host": str(v.host) if v.host else None,
                }
                for v in rows
            ]
        }


# --- propose tools (nothing happens until approved) -------------------------------------------------------


class OfferTimesArgs(BaseModel):
    request: int = Field(description="Viewing request id from list_attention or get_conversation")
    times: list[str] = Field(min_length=1, max_length=3, description="Local ISO times, each a 30-minute viewing")


class ProposeOfferTimes(Tool):
    name = "propose_offer_times"
    description = "Prepare an offer of 1-3 private viewing times for a lead whose request is waiting for times."
    Args = OfferTimesArgs

    def execute(self, ctx: StaffToolContext, args: OfferTimesArgs) -> dict[str, Any]:  # type: ignore[override]
        request = ViewingRequest.objects.select_related("listing", "lead").filter(pk=args.request).first()
        if request is None or request.status != "AWAITING_STAFF":
            raise ToolReject("NOT_WAITING", "That request does not exist or is not waiting for times.")
        starts = [_local(ctx, t) for t in args.times]
        for start in starts:
            conflicts = viewings.find_conflicts(
                request.listing, start, start + dt.timedelta(minutes=30), host=ctx.staff
            )
            if conflicts:
                raise ToolReject("TIME_CONFLICT", f"{format_local(start, ctx.timezone)}: {'; '.join(conflicts)}")
        shown = ", ".join(format_local(s, ctx.timezone) for s in starts)
        return _propose(
            ctx,
            ActionKind.OFFER_TIMES,
            {"request": request.pk, "times": args.times},
            f"Offer {request.lead.name or 'the lead'} {shown} for {request.listing.title}. They will be messaged on WhatsApp.",
        )


class OpenHouseArgs(BaseModel):
    listing: int
    starts_at: str = Field(description="Local ISO time such as 2026-12-30T14:00")
    duration_minutes: int = Field(default=120, ge=30, le=360)
    capacity: int = Field(default=10, ge=1, le=100)


class ProposeOpenHouse(Tool):
    name = "propose_open_house"
    description = "Prepare an open house at a listing."
    Args = OpenHouseArgs

    def execute(self, ctx: StaffToolContext, args: OpenHouseArgs) -> dict[str, Any]:  # type: ignore[override]
        listing = Listing.objects.filter(pk=args.listing).first()
        if listing is None:
            raise ToolReject("NOT_FOUND", "No listing with that id. Use list_listings.")
        start = _local(ctx, args.starts_at)
        end = start + dt.timedelta(minutes=args.duration_minutes)
        conflicts = viewings.find_conflicts(listing, start, end)
        if conflicts:
            raise ToolReject("TIME_CONFLICT", "; ".join(conflicts))
        return _propose(
            ctx,
            ActionKind.CREATE_OPEN_HOUSE,
            {
                "listing": listing.pk,
                "starts_at": args.starts_at,
                "duration_minutes": args.duration_minutes,
                "capacity": args.capacity,
            },
            f"Create an open house at {listing.title}: {format_range(start, end, ctx.timezone)}, up to {args.capacity} visitors, hosted by you.",
        )


class MessageArgs(BaseModel):
    conversation: int
    text: str = Field(min_length=1, max_length=1000)


class ProposeMessage(Tool):
    name = "propose_message"
    description = "Prepare a WhatsApp message to a lead, sent as the staff member. Sending takes the conversation over from the assistant."
    Args = MessageArgs

    def execute(self, ctx: StaffToolContext, args: MessageArgs) -> dict[str, Any]:  # type: ignore[override]
        c = _conversation(args.conversation)
        if c.lead.is_opted_out:
            raise ToolReject("OPTED_OUT", "This lead opted out; nothing may be sent to them.")
        if not c.last_inbound_at or timezone.now() - c.last_inbound_at > dt.timedelta(hours=24):
            raise ToolReject(
                "WINDOW_CLOSED", "WhatsApp only allows free-form messages within 24 hours of the lead's last message."
            )
        return _propose(
            ctx,
            ActionKind.SEND_MESSAGE,
            {"conversation": c.pk, "text": args.text},
            f"Send to {_name(c)}: “{args.text}” (this takes the conversation over from the assistant).",
        )


class NoteArgs(BaseModel):
    conversation: int
    text: str = Field(min_length=1, max_length=500)


class ProposeNote(Tool):
    name = "propose_note"
    description = "Prepare a note that steers the lead-facing assistant in one conversation (never sent to the lead)."
    Args = NoteArgs

    def execute(self, ctx: StaffToolContext, args: NoteArgs) -> dict[str, Any]:  # type: ignore[override]
        c = _conversation(args.conversation)
        return _propose(
            ctx,
            ActionKind.ADD_NOTE,
            {"conversation": c.pk, "text": args.text},
            f"Add a note to the assistant for {_name(c)}: “{args.text}”.",
        )


class ConversationActionArgs(BaseModel):
    conversation: int
    action: Literal["TAKE_OVER", "HAND_BACK", "CLOSE"]


class ProposeConversationAction(Tool):
    name = "propose_conversation_action"
    description = "Prepare to take over, hand back to the assistant, or close a conversation."
    Args = ConversationActionArgs

    def execute(self, ctx: StaffToolContext, args: ConversationActionArgs) -> dict[str, Any]:  # type: ignore[override]
        c = _conversation(args.conversation)
        if c.status == ConversationStatus.CLOSED:
            raise ToolReject("CLOSED", "That conversation is already closed.")
        if args.action == "HAND_BACK" and c.status != ConversationStatus.HUMAN_ACTIVE:
            raise ToolReject("NOT_OWNED", "Only a conversation a person has taken over can be handed back.")
        kind = {
            "TAKE_OVER": ActionKind.TAKE_OVER,
            "HAND_BACK": ActionKind.HAND_BACK,
            "CLOSE": ActionKind.CLOSE_CONVERSATION,
        }[args.action]
        verb = {"TAKE_OVER": "Take over", "HAND_BACK": "Hand back to the assistant", "CLOSE": "Close"}[args.action]
        return _propose(ctx, kind, {"conversation": c.pk}, f"{verb}: conversation with {_name(c)}.")


class CancelViewingArgs(BaseModel):
    request: int


class ProposeCancelViewing(Tool):
    name = "propose_cancel_viewing"
    description = "Prepare to cancel a viewing request or booking."
    Args = CancelViewingArgs

    def execute(self, ctx: StaffToolContext, args: CancelViewingArgs) -> dict[str, Any]:  # type: ignore[override]
        request = (
            ViewingRequest.objects.select_related("listing", "lead")
            .filter(pk=args.request, status__in=[*(s.value for s in OPEN_REQUEST_STATUSES), "CONFIRMED"])
            .first()
        )
        if request is None:
            raise ToolReject("NOT_ACTIVE", "That viewing request does not exist or is already cancelled or expired.")
        return _propose(
            ctx,
            ActionKind.CANCEL_VIEWING,
            {"request": request.pk},
            f"Cancel {request.lead.name or 'the lead'}'s viewing of {request.listing.title} (the lead is not messaged automatically).",
        )


class ListingStatusArgs(BaseModel):
    listing: int
    status: Literal["AVAILABLE", "UNDER_OFFER", "SOLD"]


class ProposeListingStatus(Tool):
    name = "propose_listing_status"
    description = "Prepare to change a listing's status (available, under offer, sold)."
    Args = ListingStatusArgs

    def execute(self, ctx: StaffToolContext, args: ListingStatusArgs) -> dict[str, Any]:  # type: ignore[override]
        listing = Listing.objects.filter(pk=args.listing).first()
        if listing is None:
            raise ToolReject("NOT_FOUND", "No listing with that id. Use list_listings.")
        if listing.status == args.status:
            raise ToolReject("NO_CHANGE", f"{listing.title} is already {args.status.lower().replace('_', ' ')}.")
        return _propose(
            ctx,
            ActionKind.SET_LISTING_STATUS,
            {"listing": listing.pk, "status": args.status},
            f"Mark {listing.title} ({listing.address_line}) as {args.status.lower().replace('_', ' ')}.",
        )


STAFF_TOOLS: list[type[Tool]] = [
    ListAttention,
    FindConversations,
    GetConversation,
    ListListings,
    ListUpcomingViewings,
    ProposeOfferTimes,
    ProposeOpenHouse,
    ProposeMessage,
    ProposeNote,
    ProposeConversationAction,
    ProposeCancelViewing,
    ProposeListingStatus,
]
STAFF_REGISTRY: dict[str, type[Tool]] = {t.name: t for t in STAFF_TOOLS}
STAFF_FINAL_SPEC = ToolSpec(
    "final_answer",
    "Reply to the staff member in 1-3 short messages. Call this last, every turn.",
    inline_schema(FinalAnswer.model_json_schema()),
)


def staff_specs() -> list[ToolSpec]:
    return [t.spec() for t in STAFF_TOOLS] + [STAFF_FINAL_SPEC]
