import datetime as dt

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from apps.conversations.models import Conversation, Handoff, Message, StaffInstruction
from apps.core.models import AuditEntry
from apps.people.models import Lead
from apps.viewings.models import Viewing, ViewingRequest

pytestmark = pytest.mark.django_db(transaction=True)


@pytest.fixture
def api(staff):
    client = APIClient()
    client.force_authenticate(staff)
    return client


@pytest.fixture
def api2(staff2):
    client = APIClient()
    client.force_authenticate(staff2)
    return client


def test_everything_requires_a_login(conversation):
    client = APIClient()
    for url in ("/api/conversations/", "/api/leads/", "/api/listings/", "/api/health/", "/api/audit/"):
        assert client.get(url).status_code in (401, 403)


def test_login_rejects_bad_credentials_and_accepts_good_ones(staff):
    client = APIClient()
    assert (
        client.post("/api/auth/login/", {"email": "sara@maple.test", "password": "nope"}, format="json").status_code
        == 400
    )
    assert (
        client.post("/api/auth/login/", {"email": "sara@maple.test", "password": "pw"}, format="json").status_code
        == 200
    )
    assert client.get("/api/auth/me/").json()["email"] == "sara@maple.test"


def test_take_over_is_an_atomic_claim(api, api2, conversation):
    first = api.post(f"/api/conversations/{conversation.pk}/take_over/")
    assert first.status_code == 200 and first.json()["status"] == "HUMAN_ACTIVE"
    second = api2.post(f"/api/conversations/{conversation.pk}/take_over/")
    assert second.status_code == 409
    assert Handoff.objects.get().category == "STAFF_TAKEOVER"


def test_staff_reply_sends_to_the_lead_and_takes_over(api, conversation):
    response = api.post(f"/api/conversations/{conversation.pk}/reply/", {"text": "Hi, Sara here"}, format="json")
    assert response.status_code == 201
    conversation.refresh_from_db()
    assert conversation.status == "HUMAN_ACTIVE"
    assert Message.objects.filter(conversation=conversation, sender="STAFF", body="Hi, Sara here").exists()


def test_at_agent_text_is_an_internal_instruction_and_never_reaches_the_lead(api, conversation):
    before = Message.objects.count()
    response = api.post(
        f"/api/conversations/{conversation.pk}/reply/", {"text": "@agent do not mention discounts"}, format="json"
    )
    assert response.status_code == 201
    assert Message.objects.count() == before  # nothing was queued for WhatsApp
    instruction = StaffInstruction.objects.get()
    assert instruction.text == "do not mention discounts" and instruction.status == "ACTIVE"
    conversation.refresh_from_db()
    assert conversation.status == "BOT_ACTIVE"  # an instruction does not pause the bot


def test_revoking_an_instruction_keeps_the_audit_row(api, conversation, staff):
    api.post(f"/api/conversations/{conversation.pk}/instructions/", {"text": "be brief"}, format="json")
    instruction = StaffInstruction.objects.get()
    api.post(f"/api/conversations/{conversation.pk}/instructions/{instruction.pk}/revoke/")
    instruction.refresh_from_db()
    assert instruction.status == "REVOKED" and instruction.revoked_by == staff


def test_only_five_active_instructions(api, conversation):
    for i in range(5):
        assert (
            api.post(
                f"/api/conversations/{conversation.pk}/instructions/", {"text": f"rule {i}"}, format="json"
            ).status_code
            == 201
        )
    assert (
        api.post(f"/api/conversations/{conversation.pk}/instructions/", {"text": "one more"}, format="json").status_code
        == 400
    )


def test_offer_times_through_the_api_with_conflict_warning(api, conversation, lead, listing):
    request = ViewingRequest.objects.create(conversation=conversation, lead=lead, listing=listing)
    start = timezone.now().replace(minute=0, second=0, microsecond=0) + dt.timedelta(days=3)
    Viewing.objects.create(
        listing=listing, viewing_type="OPEN_HOUSE", starts_at=start, ends_at=start + dt.timedelta(hours=2), capacity=10
    )
    slot = {
        "starts_at": (start + dt.timedelta(minutes=30)).isoformat(),
        "ends_at": (start + dt.timedelta(hours=1)).isoformat(),
    }
    warned = api.post(f"/api/viewing-requests/{request.pk}/conflicts/", {"slots": [slot]}, format="json").json()
    assert warned["conflicts"][0], "the overlap with the open house should be reported to the form"
    assert api.post(f"/api/viewing-requests/{request.pk}/offer/", {"slots": [slot]}, format="json").status_code == 409
    free = {
        "starts_at": (start + dt.timedelta(hours=3)).isoformat(),
        "ends_at": (start + dt.timedelta(hours=3, minutes=30)).isoformat(),
    }
    ok = api.post(f"/api/viewing-requests/{request.pk}/offer/", {"slots": [free]}, format="json")
    assert ok.status_code == 200 and ok.json()["status"] == "OFFERS_SENT"


def test_overlapping_open_house_is_a_409(api, listing):
    start = (timezone.now() + dt.timedelta(days=2)).replace(microsecond=0)
    body = {
        "listing": listing.pk,
        "starts_at": start.isoformat(),
        "ends_at": (start + dt.timedelta(hours=2)).isoformat(),
        "capacity": 10,
    }
    assert api.post("/api/viewings/", body, format="json").status_code == 201
    assert api.post("/api/viewings/", body, format="json").status_code == 409


def test_deleting_a_listing_shows_impact_cascades_and_is_audited(api, conversation, lead, listing):
    request = ViewingRequest.objects.create(conversation=conversation, lead=lead, listing=listing)
    impact = api.get(f"/api/listings/{listing.pk}/delete-impact/").json()
    assert any(e["key"] == "requests" and e["count"] == 1 for e in impact["effects"])
    assert api.delete(f"/api/listings/{listing.pk}/").status_code == 200
    request.refresh_from_db()
    assert request.status == "CANCELLED"
    assert not type(listing).objects.filter(pk=listing.pk).exists()  # hidden by the default manager
    assert type(listing).all_objects.get(pk=listing.pk).deleted_at is not None
    assert AuditEntry.objects.filter(model="Listing", action="DELETE").exists()


def test_deleting_a_lead_cancels_requests_but_keeps_the_chat(api, conversation, lead, listing):
    ViewingRequest.objects.create(conversation=conversation, lead=lead, listing=listing)
    assert api.delete(f"/api/leads/{lead.pk}/").status_code == 200
    conversation.refresh_from_db()
    assert conversation.status == "CLOSED" and conversation.deleted_at is None  # the chat stays, read-only
    assert ViewingRequest.all_objects.get().status == "CANCELLED"


def test_forgetting_a_lead_erases_personal_data_but_keeps_the_opt_out(api, conversation, lead):
    from apps.people.models import ConsentEvent

    ConsentEvent.objects.create(phone_number=lead.phone_number, event_type="OPT_OUT", keyword="STOP")
    Message.objects.create(
        conversation=conversation, direction="INBOUND", sender="LEAD", body="my secret", created_at=timezone.now()
    )
    assert api.post(f"/api/leads/{lead.pk}/forget/").status_code == 204
    assert Message.objects.get().body == "[erased]"
    assert ConsentEvent.objects.get().phone_number.startswith("sha256:")


def test_audit_entries_are_append_only(api, staff):
    api.post("/api/areas/", {"name": "New Area", "slug": "new-area"}, format="json")
    entry = AuditEntry.objects.get()
    entry.action = "OTHER"
    with pytest.raises(RuntimeError):
        entry.save()
    with pytest.raises(RuntimeError):
        entry.delete()


def test_listing_edit_reindexes_search_chunks(api, listing):
    from apps.catalog.models import Chunk

    api.post("/api/documents/reindex/")
    assert Chunk.objects.filter(listing=listing).exists()
    api.patch(f"/api/listings/{listing.pk}/", {"description": "Now with a brand new rooftop terrace."}, format="json")
    assert "rooftop" in " ".join(Chunk.objects.filter(listing=listing).values_list("text", flat=True))


def test_settings_singleton_is_editable_and_audited(api):
    response = api.put("/api/settings/", {"agency_name": "Birch & Co", "handoff_due_minutes": 20}, format="json")
    assert response.json()["agency_name"] == "Birch & Co"
    assert AuditEntry.objects.filter(model="AgencySettings").exists()


def test_health_reports_without_error(api):
    assert api.get("/api/health/").status_code == 200


def test_a_listing_needs_no_ref_or_area_they_come_from_the_address(api):
    body = {
        "title": "Corner flat",
        "address_line": "1 Oak St",
        "city": "Austin",
        "neighborhood": "Hyde Park",
        "latitude": 30.3,
        "longitude": -97.7,
        "property_type": "APARTMENT",
        "bedrooms": 2,
        "bathrooms": 1,
        "price": 30000000,
    }
    first = api.post("/api/listings/", body, format="json")
    assert first.status_code == 201, first.content
    assert first.json()["area_name"] == "Hyde Park" and first.json()["ref"].startswith("ML-")
    second = api.post("/api/listings/", {**body, "neighborhood": ""}, format="json").json()
    assert second["area_name"] == "Austin" and second["ref"] != first.json()["ref"]


def test_geocode_proxies_photon_and_reports_an_outage(api, monkeypatch):
    from apps.catalog import geocode

    feature = {
        "geometry": {"coordinates": [-97.74, 30.27]},
        "properties": {
            "countrycode": "US",
            "housenumber": "9",
            "street": "Elm Street",
            "city": "Austin",
            "state": "Texas",
            "postcode": "78701",
            "district": "Hyde Park",
        },
    }
    abroad = {"geometry": {"coordinates": [2.3, 48.8]}, "properties": {"countrycode": "FR", "name": "Rue X"}}
    monkeypatch.setattr(geocode, "_get", lambda path, params: [feature, abroad, feature])
    hits = api.get("/api/geocode/?q=9 Elm").json()
    assert len(hits) == 1  # the French result and the duplicate are dropped
    assert (
        hits[0]["address_line"] == "9 Elm Street"
        and hits[0]["second_line"] == "Austin, TX 78701"
        and hits[0]["neighborhood"] == "Hyde Park"
    )
    assert hits[0]["latitude"] == 30.27 and hits[0]["has_number"] is True
    assert api.get("/api/geocode/?lat=30.27&lng=-97.74").json()[0]["city"] == "Austin"
    assert api.get("/api/geocode/").status_code == 400

    def down(path, params):
        raise geocode.GeocodeError("down")

    monkeypatch.setattr(geocode, "_get", down)
    assert api.get("/api/geocode/?q=x").status_code == 503


def test_starting_a_chat_with_a_new_number_makes_a_lead_and_the_assistant_opens(api, monkeypatch):
    from apps.agent import tasks

    calls = []
    monkeypatch.setattr(tasks.run_turn, "delay", lambda *a: calls.append(a))
    response = api.post("/api/conversations/start/", {"phone": "+1 415 555 0188", "name": "Mia"}, format="json")
    assert response.status_code == 201
    lead = Lead.objects.get(phone_number="+14155550188")
    conversation = Conversation.objects.get(lead=lead)
    assert lead.name == "Mia" and calls == [(conversation.pk, "STAFF_INSTRUCTION")]
    assert conversation.instructions.filter(status="ACTIVE").count() == 1 and conversation.status == "BOT_ACTIVE"


def test_starting_a_chat_with_your_own_opening_sends_it_as_the_team_and_keeps_the_bot_in_charge(api):
    response = api.post(
        "/api/conversations/start/", {"phone": "+14155550189", "message": "Hi Leo, saw your enquiry."}, format="json"
    )
    conversation = Conversation.objects.get(pk=response.json()["conversation_id"])
    assert conversation.status == "BOT_ACTIVE"
    assert (
        conversation.messages.get().body == "Hi Leo, saw your enquiry."
        and conversation.messages.get().sender == "STAFF"
    )
    assert api.post("/api/conversations/start/", {"phone": "not a number"}, format="json").status_code == 400


def test_viewings_can_be_filtered_to_one_listing(api, listing):
    from apps.viewings.models import Viewing

    start = timezone.now() + dt.timedelta(days=2)
    Viewing.objects.create(
        listing=listing, viewing_type="OPEN_HOUSE", starts_at=start, ends_at=start + dt.timedelta(hours=1), capacity=5
    )
    assert len(api.get(f"/api/viewings/?upcoming=1&listing={listing.pk}").json()["results"]) == 1
    assert api.get("/api/viewings/?upcoming=1&listing=999999").json()["results"] == []


def test_geocode_falls_back_to_the_street_when_the_house_number_is_unknown(api, monkeypatch):
    from apps.catalog import geocode

    street = {
        "geometry": {"coordinates": [-115.1, 36.0]},
        "properties": {"countrycode": "US", "name": "Palmbrook Lane", "city": "Henderson", "state": "Nevada"},
    }
    asked = []

    def fake(path, params):
        asked.append(params["q"])
        return [street] if params["q"] == "palmbrook" else []

    monkeypatch.setattr(geocode, "_get", fake)
    hit = api.get("/api/geocode/?q=7807 palmbrook").json()[0]
    assert asked == ["7807 palmbrook", "palmbrook"]
    assert (
        hit["address_line"] == "Palmbrook Lane" and hit["has_number"] is False and hit["second_line"] == "Henderson, NV"
    )
