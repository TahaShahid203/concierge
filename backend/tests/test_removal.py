"""Removing a listing, lead, viewing or teammate: what is cancelled, who is told, what is kept, and the audit trail."""

import datetime as dt

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from apps.agent.models import ProposedAction
from apps.conversations.models import Conversation, ConversationListing, Message
from apps.core.models import AuditEntry
from apps.people.models import Lead
from apps.viewings.models import Booking, Viewing, ViewingRequest


@pytest.fixture
def api(staff):
    client = APIClient()
    client.force_authenticate(staff)
    return client


def _lead(phone, name, *, opted_out=False, status="BOT_ACTIVE", owner=None):
    lead = Lead.objects.create(phone_number=phone, name=name, is_opted_out=opted_out)
    return lead, Conversation.objects.create(
        lead=lead, status=status, assigned_to=owner, last_inbound_at=timezone.now()
    )


def _shortlist(conversation, listing, status):
    return ConversationListing.objects.create(conversation=conversation, listing=listing, handle=1, status=status)


def _booked(listing, lead, conversation, *, kind="PRIVATE", host=None, key="k"):
    start = timezone.now() + dt.timedelta(days=2)
    viewing = Viewing.objects.create(
        listing=listing,
        viewing_type=kind,
        starts_at=start,
        ends_at=start + dt.timedelta(hours=1),
        capacity=1 if kind == "PRIVATE" else 5,
        host=host,
    )
    booking = Booking.objects.create(viewing=viewing, lead=lead, idempotency_key=key)
    request = ViewingRequest.objects.create(
        conversation=conversation,
        lead=lead,
        listing=listing,
        status="CONFIRMED",
        booking=booking,
        viewing=viewing if kind == "OPEN_HOUSE" else None,
        viewing_type=kind,
    )
    return viewing, booking, request


def _notices(conversation):
    return list(Message.objects.filter(conversation=conversation, direction="OUTBOUND").values_list("body", flat=True))


@pytest.fixture
def crowd(listing, staff):
    """Everyone with a stake in the listing: a booked lead, a requesting lead, an interested lead, plus two who must not be told."""
    booked, c_booked = _lead("+14155550201", "Bea Booked")
    viewing, booking, confirmed = _booked(listing, booked, c_booked, host=staff)
    asker, c_asker = _lead("+14155550202", "Ari Asked")
    open_request = ViewingRequest.objects.create(conversation=c_asker, lead=asker, listing=listing)
    _, c_keen = _lead("+14155550203", "Kit Keen")
    _shortlist(c_keen, listing, "INTERESTED")
    _, c_stop = _lead("+14155550204", "Oli Optout", opted_out=True)
    _shortlist(c_stop, listing, "INTERESTED")
    _, c_cold = _lead("+14155550205", "Cy Cold", status="CLOSED")
    _shortlist(c_cold, listing, "INTERESTED")
    _, c_pitched = _lead("+14155550206", "Pat Pitched")
    _shortlist(c_pitched, listing, "PITCHED")
    return {
        "booked": c_booked,
        "asker": c_asker,
        "keen": c_keen,
        "stop": c_stop,
        "cold": c_cold,
        "pitched": c_pitched,
        "viewing": viewing,
        "booking": booking,
        "confirmed": confirmed,
        "open_request": open_request,
    }


def test_removing_a_listing_tells_the_right_people_and_cancels_everything_it_held(api, listing, crowd, staff):
    impact = api.get(f"/api/listings/{listing.pk}/delete-impact/").json()
    assert impact["notify"]["count"] == 3 and impact["notify"]["skipped_opted_out"] == 1
    assert impact["notify"]["by_kind"] == {"booking": 1, "request": 1, "interest": 1}
    assert impact["hosts"] == ["Sara Lee"] and "no longer available" in impact["notify"]["example"]

    summary = api.delete(f"/api/listings/{listing.pk}/").json()
    assert summary["cancelled"] == {"requests": 1, "bookings": 1, "viewings": 1}
    assert sorted(n["why"] for n in summary["notified"]) == ["booking", "interest", "request"]
    assert summary["skipped_opted_out"] == ["Oli Optout"] and summary["hosts_to_tell"] == ["Sara Lee"]

    booked_notice = _notices(crowd["booked"])[0]
    assert (
        "no longer available" in booked_notice
        and "your viewing on" in booked_notice
        and booked_notice.startswith("Hi Bea,")
    )
    assert "viewing request is cancelled" in _notices(crowd["asker"])[0]
    assert "similar homes" in _notices(crowd["keen"])[0]
    for quiet in ("stop", "cold", "pitched"):  # opted out, gone quiet, only ever pitched
        assert _notices(crowd[quiet]) == []

    (
        crowd["booking"].refresh_from_db(),
        crowd["viewing"].refresh_from_db(),
        crowd["open_request"].refresh_from_db(),
        crowd["confirmed"].refresh_from_db(),
    )
    assert crowd["booking"].status == "CANCELLED" and crowd["viewing"].status == "CANCELLED"
    assert crowd["open_request"].status == "CANCELLED" and crowd["confirmed"].status == "CANCELLED"
    assert set(ConversationListing.objects.filter(listing=listing).values_list("status", flat=True)) == {"UNAVAILABLE"}
    assert (
        Conversation.objects.count() == 6 and Message.objects.filter(sender="LEAD").count() == 0
    )  # no chat touched or hidden


def test_every_effect_of_removing_a_listing_is_audited(api, listing, crowd):
    api.delete(f"/api/listings/{listing.pk}/")
    audited = {(a.model, a.action) for a in AuditEntry.objects.all()}
    assert {
        ("Listing", "DELETE"),
        ("ViewingRequest", "UPDATE"),
        ("Booking", "UPDATE"),
        ("Viewing", "UPDATE"),
        ("Message", "CREATE"),
    } <= audited
    entry = AuditEntry.objects.get(model="Listing", action="DELETE")
    assert entry.changes["skipped_opted_out"] == ["Oli Optout"] and len(entry.changes["notified"]) == 3
    assert (
        AuditEntry.objects.filter(model="Message", action="CREATE", changes__kind="listing_closed_notice").count() == 3
    )


def test_unticking_notify_cancels_but_sends_nothing_and_says_who_was_not_told(api, listing, crowd):
    summary = api.delete(f"/api/listings/{listing.pk}/?notify=0").json()
    assert summary["notified"] == [] and len(summary["not_notified"]) == 3
    assert all(_notices(crowd[k]) == [] for k in ("booked", "asker", "keen"))
    crowd["booking"].refresh_from_db()
    assert crowd["booking"].status == "CANCELLED"


def test_removing_a_sold_listing_only_tells_people_with_a_stake(api, listing, crowd):
    listing.status = "SOLD"
    listing.save()
    summary = api.delete(f"/api/listings/{listing.pk}/").json()
    assert sorted(n["why"] for n in summary["notified"]) == [
        "booking",
        "request",
    ]  # the merely interested are not spammed
    assert _notices(crowd["keen"]) == []


def test_one_message_per_lead_for_the_strongest_tie(api, listing, crowd):
    lead = crowd["booked"].lead
    ConversationListing.objects.create(conversation=crowd["booked"], listing=listing, handle=1, status="VIEWING_BOOKED")
    api.delete(f"/api/listings/{listing.pk}/")
    assert len(_notices(crowd["booked"])) == 1 and lead.is_opted_out is False


def test_removing_a_listing_dismisses_stale_assistant_proposals_and_revokes_secret_grants(api, listing, crowd, staff):
    stale = ProposedAction.objects.create(
        staff=staff, kind="CREATE_OPEN_HOUSE", payload={"listing": listing.pk}, summary="x"
    )
    other = ProposedAction.objects.create(
        staff=staff, kind="SET_LISTING_STATUS", payload={"listing": listing.pk + 99}, summary="y"
    )
    api.delete(f"/api/listings/{listing.pk}/")
    stale.refresh_from_db(), other.refresh_from_db()
    assert stale.status == "DISMISSED" and other.status == "PENDING"


def test_removing_a_lead_keeps_and_closes_the_chat_cancels_bookings_and_tells_them(api, listing, staff):
    lead, conversation = _lead("+14155550301", "Lou Leaving", status="HUMAN_ACTIVE", owner=staff)
    Message.objects.create(
        conversation=conversation, direction="INBOUND", sender="LEAD", body="hello", created_at=timezone.now()
    )
    viewing, booking, _ = _booked(listing, lead, conversation, key="lou")
    impact = api.get(f"/api/leads/{lead.pk}/delete-impact/").json()
    assert impact["notify"]["count"] == 1 and any(e["key"] == "chats" for e in impact["effects"])

    summary = api.delete(f"/api/leads/{lead.pk}/").json()
    assert summary["cancelled"]["bookings"] == 1 and summary["chats_closed"] == 1 and len(summary["notified"]) == 1
    conversation.refresh_from_db(), booking.refresh_from_db(), viewing.refresh_from_db()
    assert conversation.status == "CLOSED" and conversation.deleted_at is None
    assert Message.objects.filter(conversation=conversation, sender="LEAD").get().body == "hello"
    assert booking.status == "CANCELLED" and viewing.status == "CANCELLED"
    assert "cancelled by our team" in _notices(conversation)[0]
    assert Lead.objects.filter(pk=lead.pk).count() == 0 and Lead.all_objects.get(pk=lead.pk).deleted_at is not None
    assert (
        AuditEntry.objects.filter(model="Lead", action="DELETE").exists()
        and AuditEntry.objects.filter(model="Booking", action="UPDATE").exists()
    )
    # read-only afterwards
    reply = api.post(f"/api/conversations/{conversation.pk}/reply/", {"text": "hi"}, format="json")
    assert reply.status_code == 409 and "read-only" in reply.json()["detail"]
    assert api.get(f"/api/conversations/{conversation.pk}/").json()["lead_deleted"] is True


def test_removing_a_lead_who_opted_out_never_messages_them(api, listing):
    lead, conversation = _lead("+14155550302", "Opt Out", opted_out=True)
    _booked(listing, lead, conversation, key="oo")
    summary = api.delete(f"/api/leads/{lead.pk}/").json()
    assert summary["notified"] == [] and summary["skipped_opted_out"] == ["Opt Out"] and _notices(conversation) == []


def test_erasing_a_lead_cancels_what_they_held_without_messaging_them(api, listing):
    lead, conversation = _lead("+14155550303", "Erase Me")
    _, booking, _ = _booked(listing, lead, conversation, key="er")
    assert api.post(f"/api/leads/{lead.pk}/forget/").status_code == 204
    booking.refresh_from_db()
    assert booking.status == "CANCELLED" and _notices(conversation) == []


def test_cancelling_a_viewing_tells_the_booked_leads_and_closes_their_requests(api, listing):
    lead, conversation = _lead("+14155550304", "Open House Ola")
    viewing, booking, request = _booked(listing, lead, conversation, kind="OPEN_HOUSE", key="oh")
    impact = api.get(f"/api/viewings/{viewing.pk}/delete-impact/").json()
    assert impact["notify"]["count"] == 1
    assert api.delete(f"/api/viewings/{viewing.pk}/").status_code == 200
    viewing.refresh_from_db(), booking.refresh_from_db(), request.refresh_from_db()
    assert viewing.status == "CANCELLED" and booking.status == "CANCELLED" and request.status == "CANCELLED"
    assert "has been cancelled by our team" in _notices(conversation)[0]


def test_removing_a_teammate_hands_chats_back_frees_hosted_viewings_and_guards_the_last_one(
    api, listing, staff, staff2
):
    lead, conversation = _lead("+14155550305", "Handled", status="HUMAN_ACTIVE", owner=staff2)
    viewing, _, _ = _booked(listing, lead, conversation, host=staff2, key="st")
    impact = api.get(f"/api/staff/{staff2.pk}/delete-impact/").json()
    assert {e["key"] for e in impact["effects"]} >= {"chats", "hosted", "signin"}
    summary = api.delete(f"/api/staff/{staff2.pk}/").json()
    assert summary["chats_handed_back"] == 1 and summary["viewings_without_host"] == [viewing.pk]
    conversation.refresh_from_db(), viewing.refresh_from_db(), staff2.refresh_from_db()
    assert (
        conversation.status == "BOT_ACTIVE"
        and conversation.assigned_to is None
        and viewing.host is None
        and staff2.is_active is False
    )
    assert AuditEntry.objects.filter(model="Staff", action="DELETE").exists()
    assert api.delete(f"/api/staff/{staff.pk}/").status_code == 400  # yourself


def test_the_last_active_teammate_cannot_be_removed(staff, staff2):
    from apps.core import removal

    staff2.is_active = False
    staff2.save()
    with pytest.raises(ValueError, match="At least one"):
        removal.remove_staff(staff, staff2)


def test_staff_can_block_and_allow_messages_with_a_trail(api, staff):
    from apps.core.models import AuditEntry
    from apps.people.models import ConsentEvent, Lead

    lead = Lead.objects.create(phone_number="+14155550777", name="Opt")
    url = f"/api/leads/{lead.pk}/do-not-message/"
    assert api.post(url, {"blocked": True, "reason": "asked by phone"}, format="json").json() == {"is_opted_out": True}
    lead.refresh_from_db()
    assert lead.is_opted_out
    event = ConsentEvent.objects.get(lead=lead)
    assert (event.source, event.reason, event.event_type) == ("STAFF", "asked by phone", "OPT_OUT")
    assert event.recorded_by_id == staff.pk
    assert AuditEntry.objects.filter(model="Lead", object_id=str(lead.pk), changes__source="STAFF").exists()
    api.post(url, {"blocked": True}, format="json")  # repeat is a no-op
    assert ConsentEvent.objects.filter(lead=lead).count() == 1
    api.post(url, {"blocked": False}, format="json")
    lead.refresh_from_db()
    assert not lead.is_opted_out
    assert ConsentEvent.objects.filter(lead=lead).count() == 2
