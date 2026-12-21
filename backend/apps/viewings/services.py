"""Viewing negotiation and booking. State changes go through the state machine; bookings are made
only here, never by the model."""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from typing import Any

from django.conf import settings
from django.db import IntegrityError, transaction
from django.db.models import Count, Q
from django.utils import timezone

from apps.catalog.models import Listing
from apps.conversations.domain.enums import ShortlistStatus
from apps.conversations.models import Conversation
from apps.core.domain.timefmt import format_local, format_range
from apps.core.models import AgencySettings
from apps.core.services import write_audit
from apps.people.models import Lead
from apps.realtime.events import publish
from apps.viewings.domain.enums import (
    OPEN_REQUEST_STATUSES,
    BookingStatus,
    OfferProposedBy,
    OfferStatus,
    ViewingRequestStatus,
    ViewingStatus,
    ViewingType,
)
from apps.viewings.domain.state import assert_transition
from apps.viewings.models import Booking, Viewing, ViewingOffer, ViewingRequest


@dataclass
class ViewingRejected(Exception):
    code: str
    message: str

    def __str__(self) -> str:
        return f"{self.code}: {self.message}"


def _tz() -> str:
    return AgencySettings.load().timezone


def _notify(request: ViewingRequest) -> None:
    publish("viewing_request.updated", {"request_id": request.pk, "conversation_id": request.conversation_id})


def _move(request: ViewingRequest, target: ViewingRequestStatus, **fields: Any) -> None:
    assert_transition(request.status, target)
    request.status = target
    for key, value in fields.items():
        setattr(request, key, value)
    request.save()
    _notify(request)


def spots_left(viewing: Viewing) -> int:
    taken = Booking.objects.filter(viewing=viewing, status=BookingStatus.CONFIRMED).count()
    return max(viewing.capacity - taken, 0)


def upcoming_open_houses(listing: Listing) -> list[Viewing]:
    return list(
        Viewing.objects.filter(
            listing=listing,
            viewing_type=ViewingType.OPEN_HOUSE,
            status=ViewingStatus.SCHEDULED,
            starts_at__gt=timezone.now(),
        ).order_by("starts_at")
    )


@transaction.atomic
def request_viewing(
    conversation: Conversation,
    lead: Lead,
    listing: Listing,
    viewing_type: str,
    *,
    open_house: Viewing | None = None,
    preference: str = "",
) -> tuple[ViewingRequest, bool]:
    """Idempotent: asking again returns the open request instead of creating a second one."""
    if not lead.name.strip():
        raise ViewingRejected("NAME_REQUIRED", "Ask the lead for their name before arranging a viewing.")
    if listing.status == "SOLD" or listing.is_deleted:
        raise ViewingRejected("LISTING_UNAVAILABLE", f"{listing.ref} is no longer available.")
    if Booking.objects.filter(
        lead=lead, status=BookingStatus.CONFIRMED, viewing__listing=listing, viewing__starts_at__gt=timezone.now()
    ).exists():
        raise ViewingRejected("ALREADY_BOOKED", "The lead already has a confirmed viewing for this listing.")
    existing = ViewingRequest.objects.filter(
        conversation=conversation, listing=listing, status__in=[s.value for s in OPEN_REQUEST_STATUSES]
    ).first()
    if existing:
        if preference and preference not in existing.lead_preference:
            existing.lead_preference = f"{existing.lead_preference}; {preference}".strip("; ")[:300]
            existing.save(update_fields=["lead_preference", "updated_at"])
            _notify(existing)
        return existing, False

    now = timezone.now()
    if viewing_type == ViewingType.OPEN_HOUSE:
        if open_house is None or open_house.listing_id != listing.pk or open_house.status != ViewingStatus.SCHEDULED:
            raise ViewingRejected("OPEN_HOUSE_NOT_FOUND", "That open house does not exist for this listing.")
        if open_house.starts_at <= now:
            raise ViewingRejected("OPEN_HOUSE_PAST", "That open house has already started.")
        if spots_left(open_house) == 0:
            raise ViewingRejected("OPEN_HOUSE_FULL", "That open house is full.")
        request = ViewingRequest.objects.create(
            conversation=conversation,
            lead=lead,
            listing=listing,
            viewing_type=viewing_type,
            viewing=open_house,
            lead_preference=preference[:300],
            status=ViewingRequestStatus.AWAITING_LEAD_CONFIRM,
            expires_at=now + dt.timedelta(hours=settings.CONFIRMATION_EXPIRES_HOURS),
        )
    else:
        request = ViewingRequest.objects.create(
            conversation=conversation,
            lead=lead,
            listing=listing,
            viewing_type=ViewingType.PRIVATE,
            lead_preference=preference[:300],
            status=ViewingRequestStatus.AWAITING_STAFF,
            staff_due_at=now + dt.timedelta(minutes=AgencySettings.load().viewing_staff_due_minutes),
            expires_at=now + dt.timedelta(hours=settings.OFFERS_EXPIRE_HOURS),
        )
    _set_shortlist(conversation, listing, ShortlistStatus.VIEWING_REQUESTED)
    _notify(request)
    return request, True


def _set_shortlist(conversation: Conversation, listing: Listing, status: ShortlistStatus) -> None:
    from apps.conversations.services import set_shortlist_status

    set_shortlist_status(conversation, listing, status)


# --- staff offers times ---------------------------------------------------------------------


def find_conflicts(listing: Listing, start: dt.datetime, end: dt.datetime, host: Any = None) -> list[str]:
    """Human-readable overlaps for the staff form (listing and host)."""
    clash = Viewing.objects.filter(status=ViewingStatus.SCHEDULED, starts_at__lt=end, ends_at__gt=start)
    out = [
        f"{v.get_viewing_type_display()} at {v.listing.ref} {format_local(v.starts_at, _tz())}"
        for v in clash.filter(listing=listing).select_related("listing")
    ]
    if host is not None:
        out += [
            f"{host} is already hosting {v.listing.ref} at {format_local(v.starts_at, _tz())}"
            for v in clash.filter(host=host).select_related("listing")
        ]
    return out


@transaction.atomic
def offer_times(request: ViewingRequest, staff: Any, slots: list[tuple[dt.datetime, dt.datetime]]) -> ViewingRequest:
    """Staff proposes 1-5 times. Overlapping times are rejected here and warned about in the form."""
    request = ViewingRequest.all_objects.select_for_update().get(pk=request.pk)
    if request.status != ViewingRequestStatus.AWAITING_STAFF:
        raise ViewingRejected("NOT_AWAITING_STAFF", f"Request is {request.status}, not waiting for times.")
    if not 1 <= len(slots) <= 5:
        raise ViewingRejected("INVALID_SLOTS", "Offer between 1 and 5 times.")
    now = timezone.now()
    for start, end in slots:
        if end <= start or start <= now:
            raise ViewingRejected("INVALID_SLOTS", "Each time must be in the future and end after it starts.")
        conflicts = find_conflicts(request.listing, start, end, host=staff)
        if conflicts:
            raise ViewingRejected("TIME_CONFLICT", "; ".join(conflicts))
    for start, end in slots:
        ViewingOffer.objects.create(
            request=request,
            proposed_by=OfferProposedBy.STAFF,
            staff=staff,
            starts_at=start,
            ends_at=end,
            round=request.round,
        )
    _move(request, ViewingRequestStatus.OFFERS_SENT, staff_due_at=None)
    write_audit(staff, "UPDATE", "ViewingRequest", request.pk, {"offered": len(slots)})
    _send_offer_message(request)
    return request


def _send_offer_message(request: ViewingRequest) -> None:
    from apps.conversations.services import create_outbound

    tz = _tz()
    offers = list(
        request.offers.filter(status=OfferStatus.OFFERED, proposed_by=OfferProposedBy.STAFF).order_by("starts_at")
    )
    lines = "\n".join(f"{i}) {format_local(o.starts_at, tz)}" for i, o in enumerate(offers, 1))
    create_outbound(
        request.conversation,
        f"Our team can show {request.listing.title} ({request.listing.address_line}) at:\n{lines}\nWhich works for you?",
    )


def offer_by_index(request: ViewingRequest, index: int) -> ViewingOffer:
    offers = list(
        request.offers.filter(status=OfferStatus.OFFERED, proposed_by=OfferProposedBy.STAFF).order_by("starts_at")
    )
    if not 1 <= index <= len(offers):
        raise ViewingRejected("OFFER_NOT_FOUND", f"Choose a number between 1 and {len(offers)}.")
    return offers[index - 1]


@transaction.atomic
def accept_offer(request: ViewingRequest, offer: ViewingOffer) -> ViewingRequest:
    request = ViewingRequest.all_objects.select_for_update().get(pk=request.pk)
    if request.status != ViewingRequestStatus.OFFERS_SENT:
        raise ViewingRejected("NOT_IN_OFFERS_SENT", f"Request is {request.status}.")
    offer.refresh_from_db()
    if offer.request_id != request.pk or offer.status != OfferStatus.OFFERED:
        raise ViewingRejected("OFFER_NOT_FOUND", "That time is not on offer any more.")
    if offer.starts_at <= timezone.now() or find_conflicts(request.listing, offer.starts_at, offer.ends_at):
        offer.status = OfferStatus.WITHDRAWN
        offer.save(update_fields=["status"])
        raise ViewingRejected("OFFER_EXPIRED", "That time has passed or was taken. Ask the lead for another.")
    offer.status = OfferStatus.ACCEPTED
    offer.save(update_fields=["status"])
    request.offers.filter(status=OfferStatus.OFFERED).update(status=OfferStatus.WITHDRAWN)
    _move(
        request,
        ViewingRequestStatus.AWAITING_LEAD_CONFIRM,
        confirmation_sent_at=None,
        expires_at=timezone.now() + dt.timedelta(hours=settings.CONFIRMATION_EXPIRES_HOURS),
    )
    return request


@transaction.atomic
def reject_offers(request: ViewingRequest, note: str = "", counter_start: dt.datetime | None = None) -> ViewingRequest:
    """'None of these work': back to staff with the lead's note and an optional counter-proposal."""
    request = ViewingRequest.all_objects.select_for_update().get(pk=request.pk)
    if request.status not in (ViewingRequestStatus.OFFERS_SENT, ViewingRequestStatus.AWAITING_LEAD_CONFIRM):
        raise ViewingRejected("NOT_IN_OFFERS_SENT", f"Request is {request.status}.")
    request.offers.filter(status__in=[OfferStatus.OFFERED, OfferStatus.ACCEPTED]).update(status=OfferStatus.REJECTED)
    if counter_start:
        if counter_start <= timezone.now() or counter_start > timezone.now() + dt.timedelta(days=60):
            raise ViewingRejected("INVALID_SLOTS", "The proposed time must be in the next 60 days.")
        ViewingOffer.objects.create(
            request=request,
            proposed_by=OfferProposedBy.LEAD,
            starts_at=counter_start,
            ends_at=counter_start + dt.timedelta(minutes=30),
            round=request.round + 1,
        )
    preference = f"{request.lead_preference}; {note}".strip("; ")[:300] if note else request.lead_preference
    now = timezone.now()
    _move(
        request,
        ViewingRequestStatus.AWAITING_STAFF,
        round=request.round + 1,
        lead_preference=preference,
        staff_due_at=now + dt.timedelta(minutes=AgencySettings.load().viewing_staff_due_minutes),
        overdue_notified_at=None,
        confirmation_sent_at=None,
    )
    return request


# --- confirmation -> booking -----------------------------------------------------------------


def confirmation_text(request: ViewingRequest) -> str:
    """Written by code from database records, never by the model."""
    tz = _tz()
    if request.viewing_type == ViewingType.OPEN_HOUSE and request.viewing:
        when = format_range(request.viewing.starts_at, request.viewing.ends_at, tz)
        what = "attend the open house at"
    else:
        accepted = request.offers.filter(status=OfferStatus.ACCEPTED).order_by("-id").first()
        when = format_local(accepted.starts_at, tz) if accepted else "the agreed time"
        what = "view"
    return (
        f"Please confirm: {what} {request.listing.title} ({request.listing.address_line}) on {when}. "
        "Reply YES to confirm."
    )


def pending_confirmations(conversation: Conversation) -> list[ViewingRequest]:
    now = timezone.now()
    return [
        r
        for r in ViewingRequest.objects.filter(
            conversation=conversation, status=ViewingRequestStatus.AWAITING_LEAD_CONFIRM
        ).select_related("listing", "viewing")
        if r.expires_at is None or r.expires_at > now
    ]


class _SlotTaken(Exception):
    """The time was taken between the offer and the YES (raised inside the booking transaction)."""


class _ConfirmationExpired(Exception):
    pass


def book(request: ViewingRequest) -> Booking:
    """Create the booking. The classifier + checks have already said yes; the database has the last word.

    State changes caused by a failed attempt (back to staff, expired) are committed in their own
    transaction BEFORE the error is raised, otherwise raising would roll them back.
    """
    try:
        return _book(request)
    except _SlotTaken as exc:
        with transaction.atomic():
            fresh = ViewingRequest.all_objects.select_for_update().get(pk=request.pk)
            fresh.offers.filter(status=OfferStatus.ACCEPTED).update(status=OfferStatus.WITHDRAWN)
            _move(fresh, ViewingRequestStatus.AWAITING_STAFF, round=fresh.round + 1, confirmation_sent_at=None)
        raise ViewingRejected("BOOKING_CONFLICT", "That time was just taken; the team will offer new times.") from exc
    except _ConfirmationExpired as exc:
        with transaction.atomic():
            _move(ViewingRequest.all_objects.select_for_update().get(pk=request.pk), ViewingRequestStatus.EXPIRED)
        raise ViewingRejected("CONFIRMATION_EXPIRED", "That confirmation expired; offer times again.") from exc


@transaction.atomic
def _book(request: ViewingRequest) -> Booking:
    request = ViewingRequest.all_objects.select_for_update().get(pk=request.pk)
    if request.status == ViewingRequestStatus.CONFIRMED and request.booking is not None:
        return request.booking  # idempotent
    if request.status != ViewingRequestStatus.AWAITING_LEAD_CONFIRM:
        raise ViewingRejected("NOT_PENDING", f"Request is {request.status}.")
    if request.expires_at and request.expires_at <= timezone.now():
        raise _ConfirmationExpired
    key = f"vr-{request.pk}-r{request.round}"
    try:
        with transaction.atomic():
            if request.viewing_type == ViewingType.OPEN_HOUSE:
                viewing = Viewing.objects.select_for_update().get(pk=request.viewing_id)
                if viewing.status != ViewingStatus.SCHEDULED:
                    raise ViewingRejected("OPEN_HOUSE_NOT_FOUND", "That open house was cancelled.")
                if spots_left(viewing) == 0:
                    raise ViewingRejected("OPEN_HOUSE_FULL", "That open house is full.")
            else:
                offer = request.offers.filter(status=OfferStatus.ACCEPTED).order_by("-id").first()
                if offer is None:
                    raise ViewingRejected("NOT_PENDING", "No accepted time on this request.")
                viewing = Viewing.objects.create(
                    listing=request.listing,
                    viewing_type=ViewingType.PRIVATE,
                    starts_at=offer.starts_at,
                    ends_at=offer.ends_at,
                    capacity=1,
                    host=offer.staff,
                )
            booking = Booking.objects.create(viewing=viewing, lead=request.lead, idempotency_key=key)
    except IntegrityError as exc:
        raise _SlotTaken from exc
    _move(request, ViewingRequestStatus.CONFIRMED, booking=booking)
    _set_shortlist(request.conversation, request.listing, ShortlistStatus.VIEWING_BOOKED)
    return booking


def booking_text(request: ViewingRequest) -> str:
    tz = _tz()
    assert request.booking is not None
    viewing = request.booking.viewing
    return (
        f"You're booked: {request.listing.title} ({request.listing.address_line}), {format_local(viewing.starts_at, tz)}. "
        "If your plans change just tell me and I'll cancel it for you."
    )


@transaction.atomic
def flush_notices(conversation: Conversation) -> int:
    """Code-written confirmation and booking messages, created once, after the reply is verified."""
    from apps.conversations.services import create_outbound

    sent = 0
    now = timezone.now()
    for request in (
        ViewingRequest.objects.select_for_update(of=("self",))
        .filter(
            conversation=conversation,
            status=ViewingRequestStatus.AWAITING_LEAD_CONFIRM,
            confirmation_sent_at__isnull=True,
        )
        .select_related("listing", "viewing")
    ):
        create_outbound(conversation, confirmation_text(request), is_system_notice=True)
        request.confirmation_sent_at = now
        request.save(update_fields=["confirmation_sent_at", "updated_at"])
        sent += 1
    for request in (
        ViewingRequest.objects.select_for_update(of=("self",))
        .filter(
            conversation=conversation,
            status=ViewingRequestStatus.CONFIRMED,
            booking_notified_at__isnull=True,
            booking__isnull=False,
        )
        .select_related("listing", "booking__viewing")
    ):
        create_outbound(conversation, booking_text(request), is_system_notice=True)
        request.booking_notified_at = now
        request.save(update_fields=["booking_notified_at", "updated_at"])
        sent += 1
    return sent


# --- cancel / status / sweeps ---------------------------------------------------------------


@transaction.atomic
def cancel_request(request: ViewingRequest, reason: str = "") -> ViewingRequest:
    request = ViewingRequest.all_objects.select_for_update().get(pk=request.pk)
    if request.status == ViewingRequestStatus.CANCELLED:
        return request  # idempotent
    if request.status == ViewingRequestStatus.CONFIRMED and request.booking_id:
        assert request.booking is not None
        assert request.booking is not None
        viewing = request.booking.viewing
        if viewing.starts_at <= timezone.now():
            raise ViewingRejected("VIEWING_IN_PAST", "That viewing has already started.")
        Booking.objects.filter(pk=request.booking_id).update(status=BookingStatus.CANCELLED)
        if viewing.viewing_type == ViewingType.PRIVATE:
            Viewing.objects.filter(pk=viewing.pk).update(status=ViewingStatus.CANCELLED)
    request.offers.filter(status=OfferStatus.OFFERED).update(status=OfferStatus.WITHDRAWN)
    _move(request, ViewingRequestStatus.CANCELLED)
    _set_shortlist(request.conversation, request.listing, ShortlistStatus.INTERESTED)
    publish("handoff.created", {"conversation_id": request.conversation_id, "note": f"Cancelled: {reason}"})
    return request


def lead_requests(lead: Lead) -> list[ViewingRequest]:
    return list(
        ViewingRequest.objects.filter(lead=lead)
        .exclude(status__in=["CANCELLED", "EXPIRED"])
        .select_related("listing", "booking__viewing", "viewing")
        .prefetch_related("offers")
        .order_by("id")
    )


def describe_request(request: ViewingRequest) -> dict[str, Any]:
    tz = _tz()
    data: dict[str, Any] = {
        "request": f"R{request.pk}",
        "listing": request.listing.ref,
        "type": request.viewing_type,
        "status": request.status,
    }
    if request.status == ViewingRequestStatus.AWAITING_STAFF:
        data["summary"] = "Waiting for the team to suggest times."
    elif request.status == ViewingRequestStatus.OFFERS_SENT:
        offers = request.offers.filter(status=OfferStatus.OFFERED, proposed_by=OfferProposedBy.STAFF).order_by(
            "starts_at"
        )
        data["offered_times"] = [f"{i}) {format_local(o.starts_at, tz)}" for i, o in enumerate(offers, 1)]
    elif request.status == ViewingRequestStatus.AWAITING_LEAD_CONFIRM:
        data["summary"] = "Waiting for the lead to confirm: " + confirmation_text(request)
    elif request.status == ViewingRequestStatus.CONFIRMED and request.booking_id:
        data["time"] = format_local(request.booking.viewing.starts_at, tz) if request.booking else ""
    return data


def sweep_expired(now: dt.datetime | None = None) -> int:
    now = now or timezone.now()
    count = 0
    for request in ViewingRequest.objects.filter(
        status__in=[s.value for s in OPEN_REQUEST_STATUSES], expires_at__lte=now
    ):
        _move(request, ViewingRequestStatus.EXPIRED)
        count += 1
    return count


def sweep_reminders(now: dt.datetime | None = None) -> int:
    """One gentle nudge per request, only inside the WhatsApp 24 h window."""
    from apps.conversations.services import create_outbound

    now = now or timezone.now()
    cutoff = now - dt.timedelta(hours=settings.REMINDER_AFTER_HOURS)
    sent = 0
    for request in ViewingRequest.objects.filter(
        status__in=[ViewingRequestStatus.OFFERS_SENT, ViewingRequestStatus.AWAITING_LEAD_CONFIRM],
        reminder_sent_at__isnull=True,
        updated_at__lte=cutoff,
    ).select_related("conversation", "listing"):
        last_inbound = request.conversation.last_inbound_at
        if last_inbound and now - last_inbound < dt.timedelta(hours=24):
            create_outbound(
                request.conversation,
                f"Just checking in about the viewing for {request.listing.title}. Let me know if you'd like to go ahead!",
                is_system_notice=True,
            )
            request.reminder_sent_at = now
            request.save(update_fields=["reminder_sent_at", "updated_at"])
            sent += 1
    return sent


def sweep_overdue(now: dt.datetime | None = None) -> int:
    """Flag staff-overdue requests; send one holding message to the lead."""
    from apps.conversations.services import create_outbound

    now = now or timezone.now()
    flagged = 0
    for request in ViewingRequest.objects.filter(
        status=ViewingRequestStatus.AWAITING_STAFF, staff_due_at__lte=now, overdue_notified_at__isnull=True
    ).select_related("conversation", "listing"):
        request.overdue_notified_at = now
        request.save(update_fields=["overdue_notified_at", "updated_at"])
        last_inbound = request.conversation.last_inbound_at
        if last_inbound and now - last_inbound < dt.timedelta(hours=24):
            create_outbound(
                request.conversation,
                "Thanks for your patience, our team is still checking times for your viewing and will get back to you shortly.",
                is_system_notice=True,
            )
        publish("viewing_request.updated", {"request_id": request.pk, "overdue": True})
        flagged += 1
    return flagged


def impact_for_listing(listing: Listing) -> dict[str, int]:
    return {
        "open_requests": ViewingRequest.objects.filter(
            listing=listing, status__in=[s.value for s in OPEN_REQUEST_STATUSES]
        ).count(),
        "future_viewings": Viewing.objects.filter(
            listing=listing, status=ViewingStatus.SCHEDULED, starts_at__gt=timezone.now()
        ).count(),
        "confirmed_bookings": Booking.objects.filter(
            viewing__listing=listing, status=BookingStatus.CONFIRMED, viewing__starts_at__gt=timezone.now()
        ).count(),
    }


def cancel_for_listing(listing: Listing) -> dict[str, int]:
    impact = impact_for_listing(listing)
    for request in ViewingRequest.objects.filter(listing=listing, status__in=[s.value for s in OPEN_REQUEST_STATUSES]):
        cancel_request(request, "listing removed")
    Viewing.objects.filter(listing=listing, status=ViewingStatus.SCHEDULED, starts_at__gt=timezone.now()).update(
        status=ViewingStatus.CANCELLED
    )
    # Confirmed bookings are left for staff: the bot never auto-messages about cancellations.
    return impact


def agenda(days: int = 30) -> list[Viewing]:
    now = timezone.now()
    return list(
        Viewing.objects.filter(
            status=ViewingStatus.SCHEDULED,
            starts_at__gte=now - dt.timedelta(hours=1),
            starts_at__lte=now + dt.timedelta(days=days),
        )
        .select_related("listing", "host")
        .annotate(booked=Count("bookings", filter=Q(bookings__status="CONFIRMED")))
        .order_by("starts_at")
    )


@transaction.atomic
def cancel_viewing_block(viewing: Viewing, staff: Any = None) -> int:
    """Staff cancels a scheduled viewing/open house: bookings are cancelled; leads are NOT auto-messaged."""
    count = Booking.objects.filter(viewing=viewing, status=BookingStatus.CONFIRMED).update(
        status=BookingStatus.CANCELLED
    )
    Viewing.objects.filter(pk=viewing.pk).update(status=ViewingStatus.CANCELLED)
    write_audit(staff, "UPDATE", "Viewing", viewing.pk, {"cancelled_bookings": count})
    publish("viewing_request.updated", {"viewing_id": viewing.pk})
    return count
