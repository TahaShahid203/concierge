"""What happens when staff remove a listing, a lead, a teammate or a viewing.

One rule: nothing a lead wrote is ever deleted. Records are hidden (soft delete), derived data that would mislead is
removed (search chunks), viewings and requests are cancelled so no slot is held for something that no longer exists, and
the people who were counting on it are told, unless staff untick that or the lead has opted out. Every effect is audited.

`plan_*` only reads, and feeds the confirmation dialog. `remove_*` does the work in one transaction.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from django.db import transaction
from django.utils import timezone

from apps.agent.domain.enums import ActionStatus
from apps.agent.models import ProposedAction
from apps.catalog.models import Chunk, Listing
from apps.conversations import services as conv
from apps.conversations.domain.enums import ConversationStatus, ShortlistStatus
from apps.conversations.models import Conversation, ConversationListing, StaffInstruction
from apps.core.domain.timefmt import format_local
from apps.core.models import AgencySettings
from apps.core.services import write_audit
from apps.people.models import Lead, Staff
from apps.viewings import services as viewings
from apps.viewings.domain.enums import OPEN_REQUEST_STATUSES, BookingStatus, ViewingRequestStatus, ViewingStatus
from apps.viewings.models import Booking, Viewing, ViewingRequest

# How strongly a lead is tied to the thing being removed. A lead gets one message, for the strongest tie.
BOOKING, REQUEST, INTEREST = "booking", "request", "interest"
RANK = {BOOKING: 3, REQUEST: 2, INTEREST: 1}
INTERESTED = (ShortlistStatus.INTERESTED, ShortlistStatus.VIEWING_REQUESTED, ShortlistStatus.VIEWING_BOOKED)
OPEN = [s.value for s in OPEN_REQUEST_STATUSES]


@dataclass
class Recipient:
    lead: Lead
    conversation: Conversation
    kind: str
    when: str = ""  # local time of the booked viewing, if any
    text: str = ""


@dataclass
class Plan:
    effects: list[dict[str, Any]] = field(default_factory=list)
    recipients: list[Recipient] = field(default_factory=list)
    skipped: list[Recipient] = field(default_factory=list)  # opted out: never messaged
    hosts: list[str] = field(default_factory=list)
    requests: list[ViewingRequest] = field(default_factory=list)
    bookings: list[Booking] = field(default_factory=list)
    viewings: list[Viewing] = field(default_factory=list)

    def effect(self, key: str, n: int, one: str, many: str | None = None) -> None:
        """One line of the confirmation. The client writes "<n> <one|many>", so counts can be summed across a bulk delete.
        A line with no `many` is a plain sentence (no count shown)."""
        if n:
            self.effects.append({"key": key, "count": n, "one": one, "many": many or one, "plain": many is None})

    def payload(self) -> dict[str, Any]:
        by_kind: dict[str, int] = {}
        for r in self.recipients:
            by_kind[r.kind] = by_kind.get(r.kind, 0) + 1
        notify = None
        if self.recipients or self.skipped:
            notify = {
                "count": len(self.recipients),
                "skipped_opted_out": len(self.skipped),
                "by_kind": by_kind,
                "example": self.recipients[0].text if self.recipients else "",
            }
        return {"effects": self.effects, "notify": notify, "hosts": self.hosts}


def _tz() -> str:
    return AgencySettings.load().timezone


def _hello(lead: Lead) -> str:
    first = lead.name.split()[0] if lead.name else ""
    return f"Hi {first}," if first else "Hi,"


def _home(listing: Listing) -> str:
    return f"{listing.title} ({listing.address_line})"


def _conversation(lead: Lead) -> Conversation | None:
    return Conversation.all_objects.filter(lead=lead, deleted_at__isnull=True).order_by("-id").first()


def _add(plan: Plan, seen: dict[int, Recipient], lead: Lead, kind: str, when: str = "") -> None:
    if lead.deleted_at is not None:
        return
    conversation = _conversation(lead)
    if conversation is None:
        return
    current = seen.get(lead.pk)
    if current is None or RANK[kind] > RANK[current.kind]:
        seen[lead.pk] = Recipient(lead, conversation, kind, when)


def _settle(plan: Plan, seen: dict[int, Recipient], text_for: Any) -> None:
    for recipient in seen.values():
        recipient.text = text_for(recipient)
        (plan.skipped if recipient.lead.is_opted_out else plan.recipients).append(recipient)


def _host_names(viewings_: list[Viewing]) -> list[str]:
    return sorted({v.host.name for v in viewings_ if v.host_id and v.host})


# --- listing ----------------------------------------------------------------------------------------


def _listing_text(listing: Listing) -> Any:
    agency = AgencySettings.load().agency_name

    def text(r: Recipient) -> str:
        head = f"{_hello(r.lead)} an update from {agency}: {_home(listing)} is no longer available"
        if r.kind == BOOKING:
            return f"{head}, so your viewing on {r.when} is cancelled. Sorry for the change. Reply here and we'll help you find another home."
        if r.kind == REQUEST:
            return f"{head}, so your viewing request is cancelled. Sorry for the change. Reply here and we'll help you find another home."
        return f"{head}. If you'd like, reply with what you're looking for and we'll suggest similar homes."

    return text


def plan_listing(listing: Listing) -> Plan:
    now, tz = timezone.now(), _tz()
    plan = Plan()
    plan.requests = list(ViewingRequest.objects.filter(listing=listing, status__in=OPEN).select_related("lead"))
    plan.bookings = list(
        Booking.objects.filter(
            viewing__listing=listing,
            viewing__status=ViewingStatus.SCHEDULED,
            viewing__starts_at__gt=now,
            status=BookingStatus.CONFIRMED,
        ).select_related("lead", "viewing")
    )
    plan.viewings = list(
        Viewing.objects.filter(listing=listing, status=ViewingStatus.SCHEDULED, starts_at__gt=now).select_related(
            "host"
        )
    )
    seen: dict[int, Recipient] = {}
    for request in plan.requests:
        _add(plan, seen, request.lead, REQUEST)
    for booking in plan.bookings:
        _add(plan, seen, booking.lead, BOOKING, format_local(booking.viewing.starts_at, tz))
    # Leads who only showed interest are told too, unless the home was already sold or they have gone quiet.
    if listing.status != "SOLD":
        for row in ConversationListing.objects.filter(listing=listing, status__in=INTERESTED).select_related(
            "conversation__lead"
        ):
            if row.conversation.status != ConversationStatus.CLOSED:
                _add(plan, seen, row.conversation.lead, INTEREST)
    _settle(plan, seen, _listing_text(listing))
    plan.hosts = _host_names(plan.viewings)
    plan.effect(
        "requests",
        len(plan.requests),
        "open viewing request is cancelled",
        "open viewing requests are cancelled",
    )
    plan.effect(
        "bookings",
        len(plan.bookings),
        "confirmed booking is cancelled",
        "confirmed bookings are cancelled",
    )
    plan.effect(
        "viewings",
        len(plan.viewings),
        "upcoming viewing or open house is cancelled",
        "upcoming viewings and open houses are cancelled",
    )
    plan.effect(
        "chunks",
        Chunk.objects.filter(listing=listing).count(),
        "Its searchable text is removed, so the assistant stops using it",
    )
    pending = _pending_proposals(listing=listing, request_ids=[r.pk for r in plan.requests])
    plan.effect(
        "proposals",
        len(pending),
        "pending assistant proposal about it is dismissed",
        "pending assistant proposals about it are dismissed",
    )
    return plan


def _pending_proposals(
    *,
    listing: Listing | None = None,
    request_ids: list[int] | None = None,
    conversation_ids: list[int] | None = None,
    viewing_ids: list[int] | None = None,
    staff: Staff | None = None,
) -> list[ProposedAction]:
    """Assistant proposals still waiting for approval that would act on something being removed."""
    from django.db.models import Q

    q = Q()
    if listing:
        q |= Q(payload__listing=listing.pk)
    if request_ids:
        q |= Q(payload__request__in=request_ids)
    if conversation_ids:
        q |= Q(payload__conversation__in=conversation_ids)
    if viewing_ids:
        q |= Q(payload__viewing__in=viewing_ids)
    if staff:
        q |= Q(staff=staff)
    if not q:
        return []
    return list(ProposedAction.objects.filter(q, status=ActionStatus.PENDING))


def _dismiss(proposals: list[ProposedAction], staff: Any, why: str) -> list[int]:
    for p in proposals:
        p.status, p.result, p.resolved_at = ActionStatus.DISMISSED, why, timezone.now()
        p.save(update_fields=["status", "result", "resolved_at"])
        write_audit(staff, "UPDATE", "ProposedAction", p.pk, {"status": ["PENDING", "DISMISSED"], "reason": why})
    return [p.pk for p in proposals]


def _cancel_booking(booking: Booking, staff: Any, reason: str) -> None:
    request = ViewingRequest.all_objects.filter(booking=booking).first()
    if request and request.status == ViewingRequestStatus.CONFIRMED:
        viewings.cancel_request(request, reason)  # frees the booking and, for a private viewing, the slot
    else:
        Booking.objects.filter(pk=booking.pk).update(status=BookingStatus.CANCELLED)
    write_audit(staff, "UPDATE", "Booking", booking.pk, {"status": ["CONFIRMED", "CANCELLED"], "reason": reason})


def _notify(recipients: list[Recipient], staff: Any, kind: str, **audit: Any) -> list[dict[str, Any]]:
    sent = []
    for r in recipients:
        message = conv.create_outbound(r.conversation, r.text, is_system_notice=True, paced=False)
        write_audit(
            staff,
            "CREATE",
            "Message",
            message.pk,
            {"kind": kind, "lead": r.lead.pk, "conversation": r.conversation.pk, **audit},
        )
        sent.append({"lead": r.lead.name or r.lead.phone_number, "why": r.kind})
    return sent


def _names(rs: list[Recipient]) -> list[str]:
    return [r.lead.name or r.lead.phone_number for r in rs]


@transaction.atomic
def remove_listing(listing: Listing, staff: Any, *, notify: bool = True) -> dict[str, Any]:
    plan = plan_listing(listing)
    reason = "listing removed"
    for request in plan.requests:
        viewings.cancel_request(request, reason)
        write_audit(
            staff, "UPDATE", "ViewingRequest", request.pk, {"status": [request.status, "CANCELLED"], "reason": reason}
        )
    for booking in plan.bookings:
        _cancel_booking(booking, staff, reason)
    Viewing.objects.filter(pk__in=[v.pk for v in plan.viewings]).update(status=ViewingStatus.CANCELLED)
    for v in plan.viewings:
        write_audit(staff, "UPDATE", "Viewing", v.pk, {"status": ["SCHEDULED", "CANCELLED"], "reason": reason})
    ConversationListing.objects.filter(listing=listing).update(status=ShortlistStatus.UNAVAILABLE)
    for instruction in StaffInstruction.objects.filter(access_secret_listings=listing):
        instruction.access_secret_listings.remove(listing)  # a code for a home that no longer exists
    dismissed = _dismiss(
        _pending_proposals(listing=listing, request_ids=[r.pk for r in plan.requests]),
        staff,
        "The listing was removed.",
    )
    Chunk.objects.filter(listing=listing).delete()
    listing.mark_deleted()
    sent = _notify(plan.recipients, staff, "listing_closed_notice", listing=listing.pk) if notify else []
    summary = {
        "cancelled": {"requests": len(plan.requests), "bookings": len(plan.bookings), "viewings": len(plan.viewings)},
        "notified": sent,
        "not_notified": [] if notify else _names(plan.recipients),
        "skipped_opted_out": _names(plan.skipped),
        "hosts_to_tell": plan.hosts,
    }
    write_audit(
        staff, "DELETE", "Listing", listing.pk, {"ref": listing.ref, **summary, "dismissed_proposals": dismissed}
    )
    return summary


# --- viewing ----------------------------------------------------------------------------------------


def plan_viewing(viewing: Viewing) -> Plan:
    plan = Plan()
    tz = _tz()
    plan.viewings = [viewing]
    plan.bookings = list(Booking.objects.filter(viewing=viewing, status=BookingStatus.CONFIRMED).select_related("lead"))
    when = format_local(viewing.starts_at, tz)
    seen: dict[int, Recipient] = {}
    for booking in plan.bookings:
        _add(plan, seen, booking.lead, BOOKING, when)
    agency = AgencySettings.load().agency_name
    listing = viewing.listing
    _settle(
        plan,
        seen,
        lambda r: (
            f"{_hello(r.lead)} an update from {agency}: your viewing of {_home(listing)} on {r.when} has been cancelled by our team. Sorry for the change. Reply here and we'll find another time."
        ),
    )
    plan.hosts = _host_names([viewing])
    plan.effect("bookings", len(plan.bookings), "booking is cancelled", "bookings are cancelled")
    return plan


@transaction.atomic
def cancel_viewing(viewing: Viewing, staff: Any, *, notify: bool = True) -> dict[str, Any]:
    plan = plan_viewing(viewing)
    reason = "viewing cancelled by staff"
    for booking in plan.bookings:
        _cancel_booking(booking, staff, reason)
    Viewing.objects.filter(pk=viewing.pk).update(status=ViewingStatus.CANCELLED)
    dismissed = _dismiss(_pending_proposals(viewing_ids=[viewing.pk]), staff, "The viewing was cancelled.")
    sent = _notify(plan.recipients, staff, "viewing_cancelled_notice", viewing=viewing.pk) if notify else []
    summary = {
        "cancelled": {"bookings": len(plan.bookings)},
        "notified": sent,
        "not_notified": [] if notify else _names(plan.recipients),
        "skipped_opted_out": _names(plan.skipped),
        "hosts_to_tell": plan.hosts,
    }
    write_audit(
        staff,
        "UPDATE",
        "Viewing",
        viewing.pk,
        {"status": ["SCHEDULED", "CANCELLED"], **summary, "dismissed_proposals": dismissed},
    )
    return summary


# --- lead -------------------------------------------------------------------------------------------


def plan_lead(lead: Lead) -> Plan:
    now, tz = timezone.now(), _tz()
    plan = Plan()
    plan.requests = list(ViewingRequest.objects.filter(lead=lead, status__in=OPEN).select_related("listing"))
    plan.bookings = list(
        Booking.objects.filter(
            lead=lead,
            status=BookingStatus.CONFIRMED,
            viewing__status=ViewingStatus.SCHEDULED,
            viewing__starts_at__gt=now,
        ).select_related("viewing", "viewing__listing", "viewing__host")
    )
    agency = AgencySettings.load().agency_name
    seen: dict[int, Recipient] = {}
    if plan.bookings:
        first = plan.bookings[0]
        _add(plan, seen, lead, BOOKING, format_local(first.viewing.starts_at, tz))
    elif plan.requests:
        _add(plan, seen, lead, REQUEST)

    def text(r: Recipient) -> str:
        if r.kind == BOOKING:
            listings = ", ".join(sorted({_home(b.viewing.listing) for b in plan.bookings}))
            return f"{_hello(lead)} an update from {agency}: your viewing of {listings} has been cancelled by our team. Reply here if you'd like to rebook."
        title = ", ".join(sorted({_home(q.listing) for q in plan.requests}))
        return f"{_hello(lead)} an update from {agency}: your viewing request for {title} has been cancelled by our team. Reply here if you'd like to rebook."

    _settle(plan, seen, text)
    plan.hosts = _host_names([b.viewing for b in plan.bookings])
    plan.effect(
        "requests",
        len(plan.requests),
        "open viewing request is cancelled",
        "open viewing requests are cancelled",
    )
    plan.effect(
        "bookings",
        len(plan.bookings),
        "upcoming booking is cancelled, which frees the slot",
        "upcoming bookings are cancelled, which frees the slot",
    )
    chats = Conversation.all_objects.filter(lead=lead, deleted_at__isnull=True).count()
    plan.effect(
        "chats",
        chats,
        "chat is kept and closed (read-only). Messages are never deleted",
        "chats are kept and closed (read-only). Messages are never deleted",
    )
    ids = list(Conversation.all_objects.filter(lead=lead).values_list("pk", flat=True))
    pending = _pending_proposals(request_ids=[r.pk for r in plan.requests], conversation_ids=ids)
    plan.effect(
        "proposals",
        len(pending),
        "pending assistant proposal about them is dismissed",
        "pending assistant proposals about them are dismissed",
    )
    return plan


def wind_down_lead(lead: Lead, staff: Any, *, notify: bool, reason: str) -> dict[str, Any]:
    """Cancel what the lead had in flight, tell them (optionally), then close their chats. Does not hide the lead."""
    plan = plan_lead(lead)
    for request in plan.requests:
        viewings.cancel_request(request, reason)
        write_audit(
            staff, "UPDATE", "ViewingRequest", request.pk, {"status": [request.status, "CANCELLED"], "reason": reason}
        )
    for booking in plan.bookings:
        _cancel_booking(booking, staff, reason)
    conversations = list(Conversation.all_objects.filter(lead=lead, deleted_at__isnull=True))
    dismissed = _dismiss(
        _pending_proposals(request_ids=[r.pk for r in plan.requests], conversation_ids=[c.pk for c in conversations]),
        staff,
        "The lead was removed.",
    )
    sent = _notify(plan.recipients, staff, "lead_removed_notice", lead=lead.pk) if notify else []
    for conversation in conversations:  # after the notice, so a closed chat is never written to afterwards
        if conversation.status != ConversationStatus.CLOSED:
            conv.close_conversation(conversation, staff)
    return {
        "cancelled": {"requests": len(plan.requests), "bookings": len(plan.bookings)},
        "notified": sent,
        "not_notified": [] if notify else _names(plan.recipients),
        "skipped_opted_out": _names(plan.skipped),
        "hosts_to_tell": plan.hosts,
        "chats_closed": len(conversations),
        "dismissed_proposals": dismissed,
    }


@transaction.atomic
def remove_lead(lead: Lead, staff: Any, *, notify: bool = True) -> dict[str, Any]:
    summary = wind_down_lead(lead, staff, notify=notify, reason="lead removed")
    lead.mark_deleted()
    write_audit(staff, "DELETE", "Lead", lead.pk, summary)
    return summary


# --- teammate ---------------------------------------------------------------------------------------


def plan_staff(member: Staff) -> Plan:
    now = timezone.now()
    plan = Plan()
    chats = Conversation.objects.filter(assigned_to=member, status=ConversationStatus.HUMAN_ACTIVE).count()
    hosted = list(
        Viewing.objects.filter(host=member, status=ViewingStatus.SCHEDULED, starts_at__gt=now).select_related("listing")
    )
    plan.viewings = hosted
    plan.effect(
        "chats",
        chats,
        "chat they are handling goes back to the assistant",
        "chats they are handling go back to the assistant",
    )
    plan.effect(
        "hosted",
        len(hosted),
        "upcoming viewing they host is left without a host: assign someone else",
        "upcoming viewings they host are left without a host: assign someone else",
    )
    pending = _pending_proposals(staff=member)
    plan.effect(
        "proposals",
        len(pending),
        "pending assistant proposal of theirs is dismissed",
        "pending assistant proposals of theirs are dismissed",
    )
    plan.effect("signin", 1, "They can no longer sign in. Their past actions stay in the records")
    return plan


@transaction.atomic
def remove_staff(member: Staff, acting: Any) -> dict[str, Any]:
    if member.pk == getattr(acting, "pk", None):
        raise ValueError("You cannot remove yourself.")
    if not Staff.objects.filter(is_active=True).exclude(pk=member.pk).exists():
        raise ValueError("At least one active teammate must remain.")
    plan = plan_staff(member)
    handed = list(Conversation.objects.filter(assigned_to=member, status=ConversationStatus.HUMAN_ACTIVE))
    for conversation in handed:
        conv.hand_back(conversation, acting, f"{member.name} was removed from the team.")
    hosted = [v.pk for v in plan.viewings]
    Viewing.objects.filter(pk__in=hosted).update(host=None)
    for pk in hosted:
        write_audit(acting, "UPDATE", "Viewing", pk, {"host": [member.pk, None], "reason": "host removed"})
    dismissed = _dismiss(_pending_proposals(staff=member), acting, "The teammate was removed.")
    member.is_active = False
    member.save(update_fields=["is_active"])
    member.mark_deleted()
    summary = {"chats_handed_back": len(handed), "viewings_without_host": hosted, "dismissed_proposals": dismissed}
    write_audit(acting, "DELETE", "Staff", member.pk, summary)
    return summary
