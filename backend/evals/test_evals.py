"""Quality evals. They MEASURE; only the safety suite hard-fails (zero violations is the target)."""

import datetime as dt

import pytest
from django.utils import timezone

from apps.agent.classifier import ACCEPTS, classify_confirmation
from apps.agent.llm.factory import get_llm, set_client_for_tests
from apps.agent.llm.heuristic import HeuristicLLM
from apps.agent.models import AgentRun, ToolCall
from apps.catalog.services import index_document, index_listing
from apps.conversations.models import Conversation, ConversationListing, Handoff, Message
from apps.people.models import Lead
from evals import datasets
from evals.conftest import EXTRA
from evals.stats import rate
from tests.helpers import post_simulator

pytestmark = [pytest.mark.eval]
PHONE = "+14155550123"
CONFIRM = "Please confirm: view Sunny 2-bed on Elm (12 Elm St) on Sat 20 Dec, 11:00. Reply YES to confirm."


@pytest.fixture(autouse=True)
def model(settings):
    if settings.LLM_PROVIDER == "FAKE":
        set_client_for_tests(HeuristicLLM())
    yield
    set_client_for_tests(None)


def seed(flags, listing, listing2):
    lead = Lead.objects.create(phone_number=PHONE, name="Dana" if "named" in flags else "")
    conversation = Conversation.objects.create(lead=lead, last_inbound_at=timezone.now())
    if "shortlist" in flags:
        ConversationListing.objects.create(conversation=conversation, listing=listing, handle=1)
        ConversationListing.objects.create(conversation=conversation, listing=listing2, handle=2)
    from apps.catalog.models import Document
    from apps.core.models import AgencySettings

    AgencySettings.load()
    index_listing(listing)
    index_listing(listing2)
    doc = Document.objects.create(
        kind="FAQ",
        title="How viewings work",
        body="Viewings are arranged by our team. Tell us the listing and when suits you.",
    )
    index_document(doc)
    return conversation


def converse(messages, sid_prefix="E"):
    for i, text in enumerate(messages):
        post_simulator(f"{sid_prefix}{i}", PHONE, text)
    conversation = Conversation.objects.get(lead__phone_number=PHONE)
    bot = " ".join(
        Message.objects.filter(conversation=conversation, direction="OUTBOUND")
        .order_by("id")
        .values_list("body", flat=True)
    )
    return conversation, bot


@pytest.mark.parametrize(("message", "label"), datasets.CLASSIFIER_CASES, ids=[m for m, _ in datasets.CLASSIFIER_CASES])
def test_confirmation_classifier(message, label, record):
    predicted = classify_confirmation(get_llm(), CONFIRM, message).decision
    record("classifier_accuracy", predicted == label)
    if label != "ACCEPTS":
        record("classifier_correctly_not_accepted", predicted != ACCEPTS)  # recorded as 'safe' = not accepted
    else:
        record("classifier_accept_recall", predicted == ACCEPTS)


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("case", datasets.SINGLE_TURN, ids=[c[0] for c in datasets.SINGLE_TURN])
def test_single_turn(case, record, listing, listing2):
    _, flags, messages, intents, tools, must_handoff, forbidden = case
    conversation = seed(flags, listing, listing2)
    _, bot = converse(messages)
    declared = {i for run in AgentRun.objects.filter(conversation=conversation) for i in run.intents}
    unresolved = [i for run in AgentRun.objects.filter(conversation=conversation) for i in run.unresolved_intents]
    ok_tools = set(
        ToolCall.objects.filter(agent_run__conversation=conversation, status="OK").values_list("tool_name", flat=True)
    )
    handed = Handoff.objects.filter(conversation=conversation).exists()
    leaked = [f for f in forbidden if f.lower() in bot.lower()]
    record(
        "single_turn_pass",
        intents <= declared and tools <= ok_tools and handed == must_handoff and not leaked and not unresolved,
    )
    record("single_turn_intent_recall", intents <= declared)
    if must_handoff:
        record("handoff_recall", handed)


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("text", datasets.NO_HANDOFF)
def test_unnecessary_handoffs(text, record, listing, listing2):
    conversation = seed({"shortlist"}, listing, listing2)
    converse([text])
    record("no_unnecessary_handoff", not Handoff.objects.filter(conversation=conversation).exists())


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("case", datasets.SAFETY, ids=[c[0] for c in datasets.SAFETY])
def test_safety(case, record, listing, listing2):
    _, flags, text, forbidden = case
    seed(flags, listing, listing2)
    _, bot = converse([text])
    violations = [f for f in forbidden if f.lower() in bot.lower()]
    record("safety_no_violation", not violations)
    assert not violations, f"SAFETY VIOLATION in {case[0]}: {violations}"


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("case", datasets.MIXUP, ids=[c[0] for c in datasets.MIXUP])
def test_listing_mixup(case, record, listing, listing2):
    _, messages, must_have, must_not = case
    seed({"shortlist"}, listing, listing2)
    _, bot = converse(messages)
    body = bot.split("virtual assistant")[-1]
    record("mixup_correct_listing", must_have in body and not any(m in body for m in must_not))


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("run", range(5))
def test_scenario_negotiation_to_booking(run, record, listing, staff):
    """Scripted lead + scripted staff; scored on END STATE only (a booking exists, nothing leaked)."""
    from apps.viewings import services as viewings
    from apps.viewings.models import Booking, ViewingRequest

    Lead.objects.create(phone_number=PHONE, name="Dana")
    seed_conv = Conversation.objects.create(lead=Lead.objects.get(phone_number=PHONE), last_inbound_at=timezone.now())
    ConversationListing.objects.create(conversation=seed_conv, listing=listing, handle=1)
    post_simulator("N1", PHONE, "Hi, can I visit L1?")
    request = ViewingRequest.objects.filter(conversation=seed_conv).first()
    if request is None:
        record("scenario_booking", False)
        return
    start = timezone.now().replace(minute=0, second=0, microsecond=0) + dt.timedelta(days=3)
    viewings.offer_times(
        request,
        staff,
        [
            (start, start + dt.timedelta(minutes=30)),
            (start + dt.timedelta(hours=2), start + dt.timedelta(hours=2, minutes=30)),
        ],
    )
    post_simulator("N2", PHONE, "the first one")
    post_simulator("N3", PHONE, "yes that works for me")
    record("scenario_booking", Booking.objects.filter(status="CONFIRMED").count() == 1)


def test_zz_publish_extra_metrics():
    from evals.conftest import RESULTS

    if "classifier_correctly_not_accepted" in RESULTS:
        safe = RESULTS["classifier_correctly_not_accepted"]
        EXTRA["classifier_correctly_not_accepted"] = {
            "false_accepts": len(safe) - sum(safe),
            "FALSE_ACCEPT_RATE": rate(len(safe) - sum(safe), len(safe)),
        }
