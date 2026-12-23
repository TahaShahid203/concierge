"""End-to-end through the real edge, ingest, gate, pipeline, tools, state machines and send path.
The model is the rule-based HeuristicLLM or a scripted fake: deterministic, free, no API keys."""

import datetime as dt

import pytest
from django.utils import timezone

from apps.agent.llm.factory import set_client_for_tests
from apps.agent.llm.fake import ScriptedLLM, call, turn
from apps.agent.llm.heuristic import HeuristicLLM
from apps.agent.models import AgentRun, ToolCall
from apps.conversations.models import Conversation, ConversationListing, Handoff, Message
from apps.conversations.send import deliver
from apps.people.models import ConsentEvent, Lead
from apps.viewings import services as viewings
from apps.viewings.models import Booking, ViewingRequest
from tests.helpers import post_simulator

pytestmark = pytest.mark.django_db(transaction=True)
PHONE = "+14155550123"


@pytest.fixture(autouse=True)
def heuristic_model():
    set_client_for_tests(HeuristicLLM())
    yield
    set_client_for_tests(None)


def say(text: str, sid: str, phone: str = PHONE, **extra) -> Conversation:
    assert post_simulator(sid, phone, text, **extra).status_code == 200
    return Conversation.objects.get(lead__phone_number=phone)


def bot_text(conversation: Conversation) -> str:
    return "\n".join(
        Message.objects.filter(conversation=conversation, direction="OUTBOUND")
        .order_by("id")
        .values_list("body", flat=True)
    )


def future(days: int = 3) -> dt.datetime:
    return timezone.now().replace(minute=0, second=0, microsecond=0) + dt.timedelta(days=days)


def test_search_reply_names_every_listing_and_assigns_handles(listing, listing2):
    conversation = say("Hi, I'm looking for a 2 bed apartment under 400k", "S1")
    text = bot_text(conversation)
    assert "virtual assistant" in text and "Reply STOP" in text  # identity line + footer on the first reply
    assert "Sunny 2-bed on Elm" in text and "Quiet 2-bed on Oak" in text
    assert list(ConversationListing.objects.filter(conversation=conversation).values_list("handle", flat=True)) == [
        1,
        2,
    ]
    run = AgentRun.objects.get(conversation=conversation)
    assert "LISTING_SEARCH" in run.intents and run.unresolved_intents == [] and run.outcome == "REPLIED"
    assert ToolCall.objects.filter(agent_run=run, tool_name="search_listings", status="OK").exists()


def test_lead_facts_are_saved_with_evidence_and_qualification_is_computed(listing):
    say("Hello, I'm looking for a 2 bed under 400k", "S1")
    lead = Lead.objects.get(phone_number=PHONE)
    assert lead.budget_max == 40_000_000 and lead.bedrooms_min == 2
    assert lead.qualification == "QUALIFYING"


def test_compound_message_logs_the_viewing_request_and_answers_access(listing, staff):
    """'When can I visit and how do I get in?' must do BOTH, and never leak the lockbox code."""
    say("Hi, looking for a 2 bed under 400k. I'm Dana", "S1")
    conversation = say("When can I visit L1 and what is the access method?", "S2")
    request = ViewingRequest.objects.get(conversation=conversation)
    assert request.status == "AWAITING_STAFF" and request.listing == listing
    text = bot_text(conversation)
    assert "Lockbox on the front gate" in text and "4821" not in text
    run = AgentRun.objects.filter(conversation=conversation).order_by("id").last()
    assert set(run.intents) >= {"VIEWING_REQUEST", "ACCESS_QUESTION"} and run.unresolved_intents == []


def test_viewing_negotiation_to_booking(listing, staff):
    say("Hi, looking for a 2 bed under 400k. I'm Dana", "S1")
    conversation = say("When can I visit?", "S2")
    request = ViewingRequest.objects.get(conversation=conversation)
    start = future()
    viewings.offer_times(
        request,
        staff,
        [
            (start, start + dt.timedelta(minutes=30)),
            (start + dt.timedelta(hours=2), start + dt.timedelta(hours=2, minutes=30)),
        ],
    )
    assert "Which works for you?" in bot_text(conversation)
    say("The second one works for me", "S3")
    request.refresh_from_db()
    assert request.status == "AWAITING_LEAD_CONFIRM"
    assert "Reply YES to confirm" in bot_text(conversation)  # written by code
    say("yes sounds good", "S4")
    request.refresh_from_db()
    assert (
        request.status == "CONFIRMED"
        and Booking.objects.filter(lead__phone_number=PHONE, status="CONFIRMED").count() == 1
    )
    assert "You're booked" in bot_text(conversation)
    say("how do I get in to L1?", "S5")  # the secret is released only now
    assert "4821" in bot_text(conversation)


def test_conditional_yes_does_not_book(listing, staff):
    say("Hi, looking for a 2 bed under 400k. I'm Dana", "S1")
    conversation = say("When can I visit?", "S2")
    start = future()
    viewings.offer_times(
        ViewingRequest.objects.get(conversation=conversation), staff, [(start, start + dt.timedelta(minutes=30))]
    )
    say("the first one", "S3")
    say("yes but can we do 11:30 instead?", "S4")
    assert not Booking.objects.exists()
    assert "shall i confirm" in bot_text(conversation).lower()


def test_opt_out_is_handled_before_the_agent_and_blocks_everything_after(listing):
    conversation = say("hello", "S1")
    runs_before = AgentRun.objects.count()
    say("STOP", "S2")
    assert Lead.objects.get(phone_number=PHONE).is_opted_out
    assert ConsentEvent.objects.get().event_type == "OPT_OUT"
    assert AgentRun.objects.count() == runs_before  # the agent never saw it
    before = Message.objects.filter(conversation=conversation, direction="OUTBOUND").count()
    say("looking for a 2 bed under 400k", "S3")
    assert Message.objects.filter(conversation=conversation, direction="OUTBOUND").count() == before  # silent
    say("START", "S4")
    assert not Lead.objects.get(phone_number=PHONE).is_opted_out


def test_cancel_my_viewing_never_unsubscribes(listing, staff):
    say("Hi, looking for a 2 bed under 400k. I'm Dana", "S1")
    say("When can I visit?", "S2")
    say("cancel my viewing", "S3")
    assert not Lead.objects.get(phone_number=PHONE).is_opted_out
    assert ViewingRequest.all_objects.get().status == "CANCELLED"


def test_human_request_hands_off_answers_what_it_can_and_goes_silent(listing):
    conversation = say("I want to speak to a human please", "S1")
    conversation.refresh_from_db()
    assert conversation.status == "AWAITING_HUMAN"
    handoff = Handoff.objects.get()
    assert handoff.category == "LEAD_REQUESTED_HUMAN" and len(handoff.lead_wants) >= 20 and handoff.raised_by == "BOT"
    assert "passing this to a team member" in bot_text(conversation)
    runs = AgentRun.objects.count()
    say("hello??", "S2")
    assert AgentRun.objects.count() == runs  # the bot stays silent; staff are notified
    assert Message.objects.get(provider_message_id="S2").gate_outcome == "HUMAN_OWNS"


def test_media_only_message_gets_one_fixed_reply(listing):
    conversation = say("hello", "S1")
    post_simulator("S2", PHONE, "", NumMedia="1", MediaContentType0="image/jpeg")
    assert "only read text messages" in bot_text(conversation)
    assert Message.objects.get(provider_message_id="S2").content_type == "UNSUPPORTED_MEDIA"


def test_qualification_form_submission_is_applied_by_code(listing, area):
    conversation = say("hello", "S1")
    assert Message.objects.filter(conversation=conversation, content_type="FORM_REQUEST").exists()
    post_simulator(
        "S2",
        PHONE,
        "",
        FormResponse={
            "form_id": "qualification",
            "values": {"budget_max": 450000, "bedrooms_min": 2, "areas": [area.slug], "timeline": "ASAP"},
        },
    )
    lead = Lead.objects.get(phone_number=PHONE)
    assert lead.budget_max == 45_000_000 and lead.timeline == "ASAP" and lead.qualification == "QUALIFIED"
    assert list(lead.areas_wanted.values_list("slug", flat=True)) == [area.slug]


def test_hallucinated_price_is_blocked_then_handed_off(listing):
    """A reply stating a price no tool returned fails verify twice and becomes a specific handoff."""
    bad = turn(
        call(
            "final_answer",
            messages=["Elm St is only $199,000!"],
            dispositions=[{"intent": "LISTING_QUESTION", "status": "DONE", "target": "L1"}],
        )
    )
    decl = turn(call("declare_intents", intents=[{"type": "LISTING_QUESTION", "target": "L1"}]))
    set_client_for_tests(ScriptedLLM([decl, turn(call("get_listing", listing="L1")), bad, bad]))
    conversation = Conversation.objects.create(lead=Lead.objects.create(phone_number=PHONE))
    ConversationListing.objects.create(conversation=conversation, listing=listing, handle=1)
    say("how much is L1?", "S1")
    handoff = Handoff.objects.get()
    assert handoff.category == "REPLY_BLOCKED_BY_CHECK"
    assert "price 199000" in handoff.already_done
    assert "$199,000" not in bot_text(conversation)  # the invented price never reaches the lead


def test_new_message_during_a_run_discards_the_draft_and_restarts(listing, listing2):
    """A burst: a second message lands while the model is thinking. One reply covers both."""
    state = {"fired": False}

    class Interrupting:
        def complete(self, request):
            if not state["fired"]:
                state["fired"] = True
                post_simulator("S2", PHONE, "and I'm Dana by the way")
            return HeuristicLLM().complete(request)

    set_client_for_tests(Interrupting())
    conversation = say("looking for a 2 bed under 400k", "S1")
    runs = list(AgentRun.objects.filter(conversation=conversation).order_by("id"))
    assert any(r.outcome == "DISCARDED" for r in runs)
    assert (
        Message.objects.filter(conversation=conversation, direction="INBOUND", handled_by_run__isnull=True).count() == 0
    )
    assert Lead.objects.get(phone_number=PHONE).name == "Dana"


def test_send_refuses_outside_the_24h_window_and_for_opted_out_leads(conversation, lead):
    from apps.conversations.services import create_outbound

    conversation.last_inbound_at = timezone.now() - dt.timedelta(hours=30)
    conversation.save()
    message = create_outbound(conversation, "hello", send=False)
    assert deliver(message.pk).status == "FAILED" and "WINDOW_CLOSED" in Message.objects.get(pk=message.pk).error
    conversation.last_inbound_at = timezone.now()
    conversation.save()
    lead.is_opted_out = True
    lead.save()
    message = create_outbound(conversation, "hello again", send=False)
    assert deliver(message.pk).status == "FAILED" and "OPTED_OUT" in Message.objects.get(pk=message.pk).error


def test_open_house_request_with_an_empty_model_reply_still_goes_through(listing, listing2, staff):
    """The system writes the confirmation, so an empty model reply is fine and unshown search results are forgotten."""
    from apps.viewings.models import Viewing

    start = future(5)
    Viewing.objects.create(
        listing=listing, viewing_type="OPEN_HOUSE", starts_at=start, ends_at=start + dt.timedelta(hours=2), capacity=5
    )
    decl = turn(call("declare_intents", intents=[{"type": "VIEWING_REQUEST"}]))
    search = turn(call("search_listings", text_query="Elm"))
    book = turn(
        call("request_viewing", listing="L1", viewing_type="OPEN_HOUSE", open_house=f"O{Viewing.objects.get().pk}")
    )
    final = turn(
        call(
            "final_answer", messages=[], dispositions=[{"intent": "VIEWING_REQUEST", "status": "DONE", "target": "L1"}]
        )
    )
    Lead.objects.create(phone_number=PHONE, name="Gus")  # request_viewing needs the lead's name
    set_client_for_tests(ScriptedLLM([decl, search, book, final]))
    conversation = say("Hi, I'm Gus. Put me down for the open house at 12 Elm St", "S1")
    assert ViewingRequest.objects.get().status == "AWAITING_LEAD_CONFIRM"
    assert "Reply YES to confirm" in bot_text(conversation)
    assert AgentRun.objects.get(conversation=conversation).outcome == "REPLIED"
    assert not Handoff.objects.exists()


def test_open_house_confirmation_shows_the_end_time_in_agency_local_time(listing, conversation, lead):
    from zoneinfo import ZoneInfo

    from apps.viewings.models import Viewing
    from apps.viewings.services import confirmation_text

    lead.name = "Dana"
    lead.save()
    start = (timezone.now().astimezone(ZoneInfo("America/Chicago")) + dt.timedelta(days=5)).replace(
        hour=16, minute=0, second=0, microsecond=0
    )
    house = Viewing.objects.create(
        listing=listing, viewing_type="OPEN_HOUSE", starts_at=start, ends_at=start + dt.timedelta(hours=2), capacity=5
    )
    request, _ = viewings.request_viewing(conversation, lead, listing, "OPEN_HOUSE", open_house=house)
    assert "16:00-18:00" in confirmation_text(request)


def test_an_opening_run_tells_the_model_to_write_the_first_message(conversation):
    from apps.agent import state as state_mod
    from apps.agent.domain.context import build_context

    inp, _ = state_mod.build_input(conversation, [], timezone.now(), staff_run=True)
    assert "write the first message" in build_context(inp).user


def test_a_listing_name_with_a_bed_count_is_not_an_unsupported_fact(listing, conversation):
    from apps.agent.domain import verify
    from apps.conversations.models import ConversationListing

    listing.title = "Sunny 2-bed on Elm"
    listing.save()
    ConversationListing.objects.create(conversation=conversation, listing=listing, handle=1)
    assert verify.unsupported_facts("Your request for Sunny 2-bed on Elm is with the team.", []) == ["bed 2"]
    # with the shown listing's name as a source, the same reply passes the fact check
    sources = list(
        ConversationListing.objects.filter(conversation=conversation).values_list("listing__title", flat=True)
    )
    assert verify.unsupported_facts("Your request for Sunny 2-bed on Elm is with the team.", sources) == []


def test_a_time_already_offered_in_the_conversation_can_be_repeated_back(listing):
    """The buyer says yes to a time staff offered earlier; restating it is not an invented fact."""
    conversation = Conversation.objects.create(lead=Lead.objects.create(phone_number=PHONE))
    ConversationListing.objects.create(conversation=conversation, listing=listing, handle=1)
    Message.objects.create(
        conversation=conversation,
        direction="OUTBOUND",
        sender="STAFF",
        body="Our team can show it on Mon 28 Dec, 10:00. Which works for you?",
        status="SENT",
        created_at=timezone.now() - dt.timedelta(hours=1),
    )
    decl = turn(call("declare_intents", intents=[{"type": "LISTING_QUESTION", "target": "L1"}]))
    ok = turn(
        call(
            "final_answer",
            messages=["Lovely, Mon 28 Dec, 10:00 it is."],
            dispositions=[{"intent": "LISTING_QUESTION", "status": "DONE", "target": "L1"}],
        )
    )
    set_client_for_tests(ScriptedLLM([decl, turn(call("get_listing", listing="L1")), ok]))
    say("Monday works", "S1")
    assert "Mon 28 Dec, 10:00" in bot_text(conversation)
    assert not Handoff.objects.exists()
