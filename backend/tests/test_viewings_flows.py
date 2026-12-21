import datetime as dt

import pytest
from django.utils import timezone

from apps.conversations.models import Message
from apps.viewings import services as v
from apps.viewings.models import Booking, Viewing, ViewingRequest

pytestmark = pytest.mark.django_db(transaction=True)


def start(days=3, hour=0):
    return timezone.now().replace(minute=0, second=0, microsecond=0) + dt.timedelta(days=days, hours=hour)


@pytest.fixture
def named_lead(lead):
    return lead  # fixture lead already has a name


def test_name_is_required_before_a_viewing(conversation, lead, listing):
    lead.name = ""
    lead.save()
    with pytest.raises(v.ViewingRejected) as exc:
        v.request_viewing(conversation, lead, listing, "PRIVATE")
    assert exc.value.code == "NAME_REQUIRED"


def test_requesting_twice_returns_the_same_open_request(conversation, lead, listing):
    first, created = v.request_viewing(conversation, lead, listing, "PRIVATE", preference="saturday morning")
    second, created2 = v.request_viewing(conversation, lead, listing, "PRIVATE", preference="after 5pm")
    assert first.pk == second.pk and created and not created2
    assert "saturday morning" in second.lead_preference and "after 5pm" in second.lead_preference


def test_sold_listing_cannot_be_viewed(conversation, lead, listing):
    listing.status = "SOLD"
    listing.save()
    with pytest.raises(v.ViewingRejected, match="LISTING_UNAVAILABLE"):
        v.request_viewing(conversation, lead, listing, "PRIVATE")


def test_open_house_booking_respects_capacity(conversation, lead, listing, staff):
    from apps.people.models import Lead

    house = Viewing.objects.create(
        listing=listing, viewing_type="OPEN_HOUSE", starts_at=start(), ends_at=start(hour=2), capacity=1, host=staff
    )
    request, _ = v.request_viewing(conversation, lead, listing, "OPEN_HOUSE", open_house=house)
    assert request.status == "AWAITING_LEAD_CONFIRM" and "attend the open house" in v.confirmation_text(request)
    v.book(request)
    assert v.spots_left(house) == 0
    other = Lead.objects.create(phone_number="+14155550888", name="Eve")
    from apps.conversations.models import Conversation

    conv2 = Conversation.objects.create(lead=other)
    with pytest.raises(v.ViewingRejected, match="OPEN_HOUSE_FULL"):
        v.request_viewing(conv2, other, listing, "OPEN_HOUSE", open_house=house)


def test_cancelling_a_private_booking_frees_the_slot(conversation, lead, listing, staff):
    request, _ = v.request_viewing(conversation, lead, listing, "PRIVATE")
    v.offer_times(request, staff, [(start(), start() + dt.timedelta(minutes=30))])
    request.refresh_from_db()
    v.accept_offer(request, v.offer_by_index(request, 1))
    request.refresh_from_db()
    booking = v.book(request)
    assert Booking.objects.get().status == "CONFIRMED"
    v.cancel_request(request, "changed my mind")
    booking.refresh_from_db()
    assert booking.status == "CANCELLED" and Viewing.objects.get().status == "CANCELLED"
    Viewing.objects.create(
        listing=listing,
        viewing_type="PRIVATE",
        starts_at=start(),
        ends_at=start() + dt.timedelta(minutes=30),
        capacity=1,
    )


def test_rejecting_all_offers_loops_back_with_the_leads_counter_proposal(conversation, lead, listing, staff):
    request, _ = v.request_viewing(conversation, lead, listing, "PRIVATE")
    v.offer_times(request, staff, [(start(), start() + dt.timedelta(minutes=30))])
    request.refresh_from_db()
    v.reject_offers(request, "weekday evenings please", counter_start=start(days=5))
    request.refresh_from_db()
    assert request.status == "AWAITING_STAFF" and request.round == 2 and "weekday evenings" in request.lead_preference
    assert request.offers.filter(proposed_by="LEAD").count() == 1


def test_offers_validate_times_and_state(conversation, lead, listing, staff):
    request, _ = v.request_viewing(conversation, lead, listing, "PRIVATE")
    with pytest.raises(v.ViewingRejected, match="INVALID_SLOTS"):
        v.offer_times(request, staff, [])
    with pytest.raises(v.ViewingRejected, match="INVALID_SLOTS"):
        v.offer_times(request, staff, [(timezone.now() - dt.timedelta(days=1), timezone.now())])
    v.offer_times(request, staff, [(start(), start() + dt.timedelta(minutes=30))])
    with pytest.raises(v.ViewingRejected, match="NOT_AWAITING_STAFF"):
        v.offer_times(request, staff, [(start(days=4), start(days=4) + dt.timedelta(minutes=30))])


def test_a_time_taken_between_offer_and_yes_sends_it_back_to_staff(conversation, lead, listing, staff):
    request, _ = v.request_viewing(conversation, lead, listing, "PRIVATE")
    v.offer_times(request, staff, [(start(), start() + dt.timedelta(minutes=30))])
    request.refresh_from_db()
    v.accept_offer(request, v.offer_by_index(request, 1))
    Viewing.objects.create(
        listing=listing,
        viewing_type="PRIVATE",
        starts_at=start(),
        ends_at=start() + dt.timedelta(minutes=30),
        capacity=1,
    )
    request.refresh_from_db()
    with pytest.raises(v.ViewingRejected, match="BOOKING_CONFLICT"):
        v.book(request)
    request.refresh_from_db()
    assert request.status == "AWAITING_STAFF" and request.round == 2


def test_stale_confirmations_expire(conversation, lead, listing, staff):
    request, _ = v.request_viewing(conversation, lead, listing, "PRIVATE")
    v.offer_times(request, staff, [(start(), start() + dt.timedelta(minutes=30))])
    request.refresh_from_db()
    v.accept_offer(request, v.offer_by_index(request, 1))
    ViewingRequest.objects.filter(pk=request.pk).update(expires_at=timezone.now() - dt.timedelta(hours=1))
    request.refresh_from_db()
    with pytest.raises(v.ViewingRejected, match="CONFIRMATION_EXPIRED"):
        v.book(request)


def test_sweepers_expire_remind_and_flag_overdue(conversation, lead, listing, staff):
    request, _ = v.request_viewing(conversation, lead, listing, "PRIVATE")
    ViewingRequest.objects.filter(pk=request.pk).update(staff_due_at=timezone.now() - dt.timedelta(minutes=1))
    assert v.sweep_overdue() == 1 and v.sweep_overdue() == 0  # one holding message only
    assert Message.objects.filter(body__contains="still checking").count() == 1
    v.offer_times(ViewingRequest.objects.get(pk=request.pk), staff, [(start(), start() + dt.timedelta(minutes=30))])
    ViewingRequest.objects.filter(pk=request.pk).update(updated_at=timezone.now() - dt.timedelta(hours=5))
    assert v.sweep_reminders() == 1 and v.sweep_reminders() == 0
    ViewingRequest.objects.filter(pk=request.pk).update(expires_at=timezone.now() - dt.timedelta(minutes=1))
    assert v.sweep_expired() == 1
    assert ViewingRequest.objects.get(pk=request.pk).status == "EXPIRED"


def test_describe_and_agenda_and_impact(conversation, lead, listing, staff):
    request, _ = v.request_viewing(conversation, lead, listing, "PRIVATE")
    assert "Waiting for the team" in v.describe_request(request)["summary"]
    Viewing.objects.create(
        listing=listing, viewing_type="OPEN_HOUSE", starts_at=start(), ends_at=start(hour=2), capacity=5
    )
    assert len(v.agenda()) == 1
    assert v.impact_for_listing(listing) == {"open_requests": 1, "future_viewings": 1, "confirmed_bookings": 0}
    v.cancel_for_listing(listing)
    assert v.impact_for_listing(listing)["open_requests"] == 0
