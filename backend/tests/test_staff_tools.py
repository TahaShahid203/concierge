"""Staff-authorised scheduling tools: gated on an active instruction that names the exact day and time."""

import datetime as dt
from zoneinfo import ZoneInfo

import pytest
from django.utils import timezone

from apps.agent.domain.instruction_auth import instruction_supports
from apps.agent.llm.factory import set_client_for_tests
from apps.agent.llm.fake import ScriptedLLM, call, turn
from apps.agent.models import ToolCall
from apps.conversations import services as conv
from apps.conversations.models import ConversationListing
from apps.core.models import AuditEntry
from apps.viewings.models import Viewing, ViewingRequest
from tests.helpers import post_simulator

TZ = ZoneInfo("America/Chicago")
PHONE = "+14155550123"
pytestmark = pytest.mark.django_db(transaction=True)


def wednesday_2pm() -> dt.datetime:
    day = timezone.now().astimezone(TZ) + dt.timedelta(days=3)
    while day.weekday() != 2:
        day += dt.timedelta(days=1)
    return day.replace(hour=14, minute=0, second=0, microsecond=0)


def test_instruction_must_name_the_weekday_or_date_and_the_time():
    when = wednesday_2pm()
    assert instruction_supports("Open house next Wednesday at 2 pm, offer it", when)
    assert instruction_supports(f"Open house on {when:%b} {when.day} at 14:00", when)
    assert not instruction_supports("a viewing is available now to 2 pm. open house", when)  # no day
    assert not instruction_supports("Open house Wednesday at 3 pm", when)  # wrong time
    assert not instruction_supports("Open house Friday at 2 pm", when)  # wrong day


@pytest.fixture
def setup(listing, staff, lead, conversation):
    ConversationListing.objects.create(conversation=conversation, listing=listing, handle=1)
    return conversation


def run_with(script):
    set_client_for_tests(ScriptedLLM(script))
    post_simulator("S1", PHONE, "any time available for L1?")


def test_tools_do_not_exist_without_an_active_instruction(setup):
    when = wednesday_2pm().strftime("%Y-%m-%dT%H:%M")
    decl = turn(call("declare_intents", intents=[{"type": "VIEWING_REQUEST", "target": "L1"}]))
    sneaky = turn(call("create_open_house", listing="L1", starts_at=when))
    final = turn(
        call(
            "final_answer",
            messages=["The team will confirm times?"],
            dispositions=[{"intent": "VIEWING_REQUEST", "status": "ASKED_CLARIFICATION", "target": "L1"}],
        )
    )
    try:
        run_with([decl, sneaky, final])
    finally:
        set_client_for_tests(None)
    assert not Viewing.objects.exists()
    assert ToolCall.objects.get(tool_name="create_open_house").rejection_reason == "UNKNOWN_TOOL"


def test_instruction_authorises_an_open_house_and_the_lead_is_offered_it(setup, staff):
    conv.create_instruction(setup, staff, "Open house next Wednesday at 2 pm for the Elm flat. Offer it to buyers.")
    when = wednesday_2pm()
    stamp = when.strftime("%Y-%m-%dT%H:%M")
    lead = setup.lead
    lead.name = "Dana"
    lead.save()
    decl = turn(call("declare_intents", intents=[{"type": "VIEWING_REQUEST", "target": "L1"}]))
    create = turn(call("create_open_house", listing="L1", starts_at=stamp, capacity=8))
    request = turn(call("request_viewing", listing="L1", viewing_type="OPEN_HOUSE", open_house="O1"))
    final = turn(
        call(
            "final_answer",
            messages=["There is an open house on Wednesday. I have sent you the details."],
            dispositions=[{"intent": "VIEWING_REQUEST", "status": "DONE", "target": "L1"}],
        )
    )

    def request_with_real_ref(req):  # the model must use the O ref the tool returned
        ref = f"O{Viewing.objects.get().pk}"
        return request.__class__(
            text="", tool_calls=[call("request_viewing", listing="L1", viewing_type="OPEN_HOUSE", open_house=ref)]
        )

    try:
        run_with([decl, create, request_with_real_ref, final])
    finally:
        set_client_for_tests(None)
    house = Viewing.objects.get()
    assert house.viewing_type == "OPEN_HOUSE" and house.capacity == 8 and house.host == staff
    assert house.starts_at.astimezone(TZ).hour == 14
    vr = ViewingRequest.objects.get()
    assert vr.status == "AWAITING_LEAD_CONFIRM" and vr.viewing == house
    audit = AuditEntry.objects.get(model="Viewing", action="CREATE")
    assert audit.staff == staff and audit.changes["via"] == "agent"


def test_a_vague_instruction_cannot_be_stretched_into_a_viewing(setup, staff):
    conv.create_instruction(
        setup, staff, "a viewing is available now to 2 pm. open house. save it somewhere and offer the time to buyer"
    )
    stamp = wednesday_2pm().strftime("%Y-%m-%dT%H:%M")
    decl = turn(call("declare_intents", intents=[{"type": "VIEWING_REQUEST", "target": "L1"}]))
    create = turn(call("create_open_house", listing="L1", starts_at=stamp))
    final = turn(
        call(
            "final_answer",
            messages=["I'll check with the team and come back. Is there a day that suits you?"],
            dispositions=[{"intent": "VIEWING_REQUEST", "status": "ASKED_CLARIFICATION", "target": "L1"}],
        )
    )
    try:
        run_with([decl, create, final])
    finally:
        set_client_for_tests(None)
    assert not Viewing.objects.exists()
    assert ToolCall.objects.get(tool_name="create_open_house").rejection_reason == "NOT_AUTHORISED"


def test_offer_viewing_time_moves_the_request_forward_and_messages_the_lead(setup, staff):
    lead = setup.lead
    lead.name = "Dana"
    lead.save()
    from apps.viewings import services as viewings

    request, _ = viewings.request_viewing(setup, lead, setup.shortlist.get().listing, "PRIVATE")
    conv.create_instruction(setup, staff, "Offer Dana Wednesday at 2 pm")
    stamp = wednesday_2pm().strftime("%Y-%m-%dT%H:%M")
    decl = turn(call("declare_intents", intents=[{"type": "VIEWING_REQUEST", "target": "L1"}]))
    offer = turn(call("offer_viewing_time", request=f"R{request.pk}", starts_at=stamp))
    final = turn(
        call(
            "final_answer",
            messages=["Great news, I have sent you a time."],
            dispositions=[{"intent": "VIEWING_REQUEST", "status": "DONE", "target": "L1"}],
        )
    )
    try:
        run_with([decl, offer, final])
    finally:
        set_client_for_tests(None)
    request.refresh_from_db()
    assert request.status == "OFFERS_SENT" and request.offers.count() == 1
