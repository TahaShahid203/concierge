from __future__ import annotations

from django.conf import settings
from django.contrib.postgres.constraints import ExclusionConstraint
from django.contrib.postgres.fields import DateTimeRangeField, RangeBoundary, RangeOperators
from django.db import models
from django.db.models import Func

from apps.core.fields import enum_check, enum_field
from apps.core.models import SoftDeleteModel, TimestampedModel
from apps.viewings.domain.enums import (
    OPEN_REQUEST_STATUSES,
    BookingStatus,
    OfferProposedBy,
    OfferStatus,
    ViewingRequestStatus,
    ViewingStatus,
    ViewingType,
)


class TsTzRange(Func):
    function = "TSTZRANGE"
    output_field = DateTimeRangeField()


class Viewing(SoftDeleteModel):
    """A time block at a listing. PRIVATE holds one lead; OPEN_HOUSE holds up to `capacity`."""

    listing = models.ForeignKey("catalog.Listing", on_delete=models.PROTECT, related_name="viewings")
    viewing_type = enum_field(ViewingType)
    starts_at = models.DateTimeField()
    ends_at = models.DateTimeField()
    capacity = models.PositiveSmallIntegerField(default=1)
    host = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="hosted_viewings"
    )
    status = enum_field(ViewingStatus, default=ViewingStatus.SCHEDULED)

    class Meta(SoftDeleteModel.Meta):
        constraints = [
            models.CheckConstraint(
                condition=models.Q(ends_at__gt=models.F("starts_at")), name="viewing_ends_after_start"
            ),
            models.CheckConstraint(
                condition=~models.Q(viewing_type=ViewingType.PRIVATE) | models.Q(capacity=1),
                name="viewing_private_capacity_one",
            ),
            models.CheckConstraint(condition=models.Q(capacity__gte=1), name="viewing_capacity_positive"),
            enum_check("viewing_type_valid", "viewing_type", ViewingType),
            enum_check("viewing_status_valid", "status", ViewingStatus),
            ExclusionConstraint(
                name="viewing_no_overlap_per_listing",
                expressions=[
                    (TsTzRange("starts_at", "ends_at", RangeBoundary()), RangeOperators.OVERLAPS),
                    ("listing", RangeOperators.EQUAL),
                ],
                condition=models.Q(status=ViewingStatus.SCHEDULED, deleted_at__isnull=True),
            ),
            ExclusionConstraint(
                name="viewing_no_overlap_per_host",
                expressions=[
                    (TsTzRange("starts_at", "ends_at", RangeBoundary()), RangeOperators.OVERLAPS),
                    ("host", RangeOperators.EQUAL),
                ],
                condition=models.Q(status=ViewingStatus.SCHEDULED, host__isnull=False, deleted_at__isnull=True),
            ),
        ]


class Booking(TimestampedModel):
    viewing = models.ForeignKey(Viewing, on_delete=models.PROTECT, related_name="bookings")
    lead = models.ForeignKey("people.Lead", on_delete=models.PROTECT, related_name="bookings")
    status = enum_field(BookingStatus, default=BookingStatus.CONFIRMED)
    idempotency_key = models.CharField(max_length=120, unique=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["viewing", "lead"],
                condition=models.Q(status=BookingStatus.CONFIRMED),
                name="booking_one_confirmed_per_lead",
            ),
            enum_check("booking_status_valid", "status", BookingStatus),
        ]


class ViewingRequest(SoftDeleteModel):
    conversation = models.ForeignKey(
        "conversations.Conversation", on_delete=models.PROTECT, related_name="viewing_requests"
    )
    lead = models.ForeignKey("people.Lead", on_delete=models.PROTECT, related_name="viewing_requests")
    listing = models.ForeignKey("catalog.Listing", on_delete=models.PROTECT, related_name="+")
    viewing_type = enum_field(ViewingType, default=ViewingType.PRIVATE)
    viewing = models.ForeignKey(
        Viewing,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="requests",
        help_text="Target open house (OPEN_HOUSE requests only).",
    )
    lead_preference = models.CharField(max_length=300, blank=True)
    status = enum_field(ViewingRequestStatus, default=ViewingRequestStatus.AWAITING_STAFF)
    round = models.PositiveSmallIntegerField(default=1)
    staff_due_at = models.DateTimeField(null=True, blank=True)
    overdue_notified_at = models.DateTimeField(null=True, blank=True)
    reminder_sent_at = models.DateTimeField(null=True, blank=True)
    expires_at = models.DateTimeField(null=True, blank=True)
    confirmation_sent_at = models.DateTimeField(null=True, blank=True)
    booking_notified_at = models.DateTimeField(null=True, blank=True)
    booking = models.OneToOneField(Booking, null=True, blank=True, on_delete=models.SET_NULL, related_name="request")

    class Meta(SoftDeleteModel.Meta):
        constraints = [
            models.UniqueConstraint(
                fields=["conversation", "listing"],
                condition=models.Q(status__in=[s.value for s in OPEN_REQUEST_STATUSES], deleted_at__isnull=True),
                name="viewingrequest_one_open_per_listing",
            ),
            enum_check("viewingrequest_status_valid", "status", ViewingRequestStatus),
            enum_check("viewingrequest_type_valid", "viewing_type", ViewingType),
        ]


class ViewingOffer(TimestampedModel):
    request = models.ForeignKey(ViewingRequest, on_delete=models.CASCADE, related_name="offers")
    proposed_by = enum_field(OfferProposedBy)
    staff = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    starts_at = models.DateTimeField()
    ends_at = models.DateTimeField()
    status = enum_field(OfferStatus, default=OfferStatus.OFFERED)
    round = models.PositiveSmallIntegerField(default=1)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=models.Q(ends_at__gt=models.F("starts_at")), name="offer_ends_after_start"
            ),
            enum_check("offer_status_valid", "status", OfferStatus),
            enum_check("offer_proposed_by_valid", "proposed_by", OfferProposedBy),
        ]
