"""Every database constraint gets a test that tries to violate it."""

import datetime as dt

import pytest
from django.apps import apps
from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.catalog.models import Listing
from apps.conversations.models import Conversation, Handoff, Message
from apps.ingest.models import InboundEvent
from apps.people.models import Lead
from apps.viewings.models import Booking, Viewing, ViewingRequest

pytestmark = pytest.mark.django_db(transaction=True)


def viewing(listing, start, minutes=30, kind="PRIVATE", capacity=1, host=None):
    return Viewing.objects.create(
        listing=listing,
        viewing_type=kind,
        starts_at=start,
        ends_at=start + dt.timedelta(minutes=minutes),
        capacity=capacity,
        host=host,
    )


def test_overlapping_viewings_on_one_listing_are_rejected(listing, t0):
    viewing(listing, t0)
    with pytest.raises(IntegrityError), transaction.atomic():
        viewing(listing, t0 + dt.timedelta(minutes=15))


def test_adjacent_viewings_are_allowed(listing, t0):
    viewing(listing, t0)
    viewing(listing, t0 + dt.timedelta(minutes=30))


def test_overlap_on_different_listings_is_allowed(listing, listing2, t0):
    viewing(listing, t0)
    viewing(listing2, t0)


def test_cancelled_viewing_frees_the_slot(listing, t0):
    first = viewing(listing, t0)
    first.status = "CANCELLED"
    first.save()
    viewing(listing, t0)


def test_open_house_also_blocks_a_private_viewing(listing, t0):
    viewing(listing, t0, minutes=120, kind="OPEN_HOUSE", capacity=20)
    with pytest.raises(IntegrityError), transaction.atomic():
        viewing(listing, t0 + dt.timedelta(minutes=30))


def test_one_host_cannot_be_in_two_places(listing, listing2, staff, t0):
    viewing(listing, t0, host=staff)
    with pytest.raises(IntegrityError), transaction.atomic():
        viewing(listing2, t0 + dt.timedelta(minutes=10), host=staff)


def test_private_viewing_must_have_capacity_one(listing, t0):
    with pytest.raises(IntegrityError), transaction.atomic():
        viewing(listing, t0, capacity=3)


def test_viewing_must_end_after_it_starts(listing, t0):
    with pytest.raises(IntegrityError), transaction.atomic():
        Viewing.objects.create(listing=listing, viewing_type="PRIVATE", starts_at=t0, ends_at=t0, capacity=1)


def test_only_one_confirmed_booking_per_lead_per_viewing(listing, lead, t0):
    v = viewing(listing, t0, kind="OPEN_HOUSE", capacity=5)
    Booking.objects.create(viewing=v, lead=lead, idempotency_key="a")
    with pytest.raises(IntegrityError), transaction.atomic():
        Booking.objects.create(viewing=v, lead=lead, idempotency_key="b")


def test_cancelled_booking_allows_rebooking(listing, lead, t0):
    v = viewing(listing, t0, kind="OPEN_HOUSE", capacity=5)
    first = Booking.objects.create(viewing=v, lead=lead, idempotency_key="a")
    first.status = "CANCELLED"
    first.save()
    Booking.objects.create(viewing=v, lead=lead, idempotency_key="b")


def test_booking_idempotency_key_is_unique(listing, lead, t0):
    v = viewing(listing, t0, kind="OPEN_HOUSE", capacity=5)
    other = Lead.objects.create(phone_number="+14155550999")
    Booking.objects.create(viewing=v, lead=lead, idempotency_key="same")
    with pytest.raises(IntegrityError), transaction.atomic():
        Booking.objects.create(viewing=v, lead=other, idempotency_key="same")


def test_one_open_viewing_request_per_listing_per_conversation(conversation, lead, listing):
    ViewingRequest.objects.create(conversation=conversation, lead=lead, listing=listing)
    with pytest.raises(IntegrityError), transaction.atomic():
        ViewingRequest.objects.create(conversation=conversation, lead=lead, listing=listing)


def test_a_closed_request_does_not_block_a_new_one(conversation, lead, listing):
    ViewingRequest.objects.create(conversation=conversation, lead=lead, listing=listing, status="CANCELLED")
    ViewingRequest.objects.create(conversation=conversation, lead=lead, listing=listing)


def test_duplicate_webhook_event_is_rejected():
    InboundEvent.objects.create(provider="SIMULATOR", provider_event_id="SM1", payload={})
    with pytest.raises(IntegrityError), transaction.atomic():
        InboundEvent.objects.create(provider="SIMULATOR", provider_event_id="SM1", payload={})


def test_same_event_id_is_fine_across_providers():
    InboundEvent.objects.create(provider="SIMULATOR", provider_event_id="SM1", payload={})
    InboundEvent.objects.create(provider="TWILIO_WHATSAPP", provider_event_id="SM1", payload={})


def test_duplicate_provider_message_id_is_rejected(conversation):
    now = timezone.now()
    kwargs = {"conversation": conversation, "direction": "INBOUND", "sender": "LEAD", "created_at": now}
    Message.objects.create(provider_message_id="SMx", **kwargs)
    with pytest.raises(IntegrityError), transaction.atomic():
        Message.objects.create(provider_message_id="SMx", **kwargs)


def test_messages_without_provider_ids_can_repeat(conversation):
    now = timezone.now()
    kwargs = {"conversation": conversation, "direction": "OUTBOUND", "sender": "BOT", "created_at": now}
    Message.objects.create(**kwargs)
    Message.objects.create(**kwargs)


def test_phone_number_is_unique_among_live_leads(lead):
    with pytest.raises(IntegrityError), transaction.atomic():
        Lead.objects.create(phone_number=lead.phone_number)


def test_deleted_lead_phone_can_be_reused(lead):
    lead.mark_deleted()
    Lead.objects.create(phone_number=lead.phone_number)


def test_budget_max_cannot_be_below_min():
    with pytest.raises(IntegrityError), transaction.atomic():
        Lead.objects.create(phone_number="+14155550777", budget_min=500, budget_max=100)


def test_one_conversation_per_lead_and_channel(lead, conversation):
    with pytest.raises(IntegrityError), transaction.atomic():
        Conversation.objects.create(lead=lead)


def test_human_active_requires_an_owner(conversation):
    conversation.status = "HUMAN_ACTIVE"
    with pytest.raises(IntegrityError), transaction.atomic():
        conversation.save()


def test_only_one_open_handoff_per_conversation(conversation):
    fields = {
        "conversation": conversation,
        "category": "COMPLAINT",
        "raised_by": "BOT",
        "lead_wants": "x" * 20,
        "already_done": "y" * 20,
        "human_must_do": "z" * 20,
    }
    Handoff.objects.create(**fields)
    with pytest.raises(IntegrityError), transaction.atomic():
        Handoff.objects.create(**fields)


def test_listing_price_must_be_positive(listing):
    listing.price = 0
    with pytest.raises(IntegrityError), transaction.atomic():
        listing.save()


def test_listing_ref_unique_among_live_listings(listing, area):
    with pytest.raises(IntegrityError), transaction.atomic():
        Listing.objects.create(
            ref=listing.ref,
            title="dup",
            address_line="x",
            area=area,
            city="c",
            property_type="HOUSE",
            bedrooms=1,
            bathrooms=1,
            price=1,
        )


def test_invalid_enum_value_is_rejected_by_the_database(listing):
    with pytest.raises(IntegrityError), transaction.atomic():
        Listing.objects.filter(pk=listing.pk).update(status="NOPE")


def test_every_enum_field_has_a_check_constraint():
    """Drift guard: a choices column without a CHECK would accept garbage."""
    missing = []
    for model in apps.get_models():
        if model._meta.app_label in {"auth", "admin", "sessions", "contenttypes"}:
            continue
        check_sql = " ".join(str(c.condition) for c in model._meta.constraints if hasattr(c, "condition"))
        for field in model._meta.get_fields():
            if getattr(field, "choices", None) and field.column and field.name not in check_sql:
                missing.append(f"{model.__name__}.{field.name}")
    assert not missing, f"enum fields without a CHECK constraint: {missing}"
