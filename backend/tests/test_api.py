import datetime as dt

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from apps.conversations.models import Conversation, Handoff, Message, StaffInstruction
from apps.core.models import AuditEntry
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
    assert impact["open_requests"] == 1
    assert api.delete(f"/api/listings/{listing.pk}/").status_code == 204
    request.refresh_from_db()
    assert request.status == "CANCELLED"
    assert not type(listing).objects.filter(pk=listing.pk).exists()  # hidden by the default manager
    assert type(listing).all_objects.get(pk=listing.pk).deleted_at is not None
    assert AuditEntry.objects.filter(model="Listing", action="DELETE").exists()


def test_soft_deleting_a_lead_cancels_requests_and_hides_the_conversation(api, conversation, lead, listing):
    ViewingRequest.objects.create(conversation=conversation, lead=lead, listing=listing)
    assert api.delete(f"/api/leads/{lead.pk}/").status_code == 204
    assert Conversation.objects.count() == 0 and ViewingRequest.all_objects.get().status == "CANCELLED"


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
