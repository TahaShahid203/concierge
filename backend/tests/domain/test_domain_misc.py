import datetime as dt

import pytest

from apps.conversations.domain.enums import HandoffCategory, HandoffPriority
from apps.conversations.domain.handoff_rules import HandoffRejected, compute_priority, validate_parts
from apps.conversations.domain.state import IllegalConversationTransition, assert_transition
from apps.ingest.domain.optout import classify_keyword
from apps.ingest.domain.signature import (
    simulator_signature,
    twilio_signature,
    verify_simulator,
    verify_twilio,
)
from apps.people.domain.enums import ConsentEventType, Qualification
from apps.people.domain.phone import normalize_phone
from apps.people.domain.qualification import LeadFacts, compute_qualification, missing_fields
from apps.viewings.domain.state import IllegalTransition
from apps.viewings.domain.state import assert_transition as assert_viewing


@pytest.mark.parametrize("text", ["STOP", " stop ", "Stop.", "UNSUBSCRIBE", "stopall"])
def test_opt_out_keywords(text):
    assert classify_keyword(text)[0] == ConsentEventType.OPT_OUT


@pytest.mark.parametrize("text", ["please stop by at 5", "cancel my viewing", "end", "quit", "stop texting me"])
def test_non_keywords_never_unsubscribe(text):
    assert classify_keyword(text) is None


def test_opt_in_keywords():
    assert classify_keyword("START")[0] == ConsentEventType.OPT_IN
    assert classify_keyword("unstop")[0] == ConsentEventType.OPT_IN


def test_twilio_signature_roundtrip_and_tamper():
    params = {"From": "whatsapp:+14155550123", "Body": "hi", "MessageSid": "SM1"}
    sig = twilio_signature("token", "https://x.test/webhooks/whatsapp/", params)
    assert verify_twilio("token", "https://x.test/webhooks/whatsapp/", params, sig)
    assert not verify_twilio("token", "https://x.test/webhooks/whatsapp/", {**params, "Body": "yo"}, sig)
    assert not verify_twilio("", "https://x.test/", params, sig)


def test_simulator_signature_window():
    body = b'{"a":1}'
    sig = simulator_signature("s", "1000", body)
    assert verify_simulator("s", "1000", body, sig, now=1100)
    assert not verify_simulator("s", "1000", body, sig, now=2000)  # replayed too late
    assert not verify_simulator("s", "1000", body + b"x", sig, now=1100)


def test_phone_normalisation():
    assert normalize_phone("whatsapp:+1 (415) 555-0123") == "+14155550123"
    with pytest.raises(ValueError):
        normalize_phone("4155550123")


def test_qualification_rules():
    assert compute_qualification(LeadFacts(), 100)[0] == Qualification.NEW
    assert compute_qualification(LeadFacts(budget_max=400), 100)[0] == Qualification.QUALIFYING
    full = LeadFacts(budget_max=400, bedrooms_min=2, timeline="ASAP")
    assert compute_qualification(full, 100)[0] == Qualification.QUALIFIED
    assert compute_qualification(LeadFacts(budget_max=50), 100)[0] == Qualification.UNQUALIFIED


def test_missing_fields_respect_priority_and_declined():
    facts = LeadFacts(bedrooms_min=2, name="Mia", declined=frozenset({"timeline"}))
    assert missing_fields(facts) == ["budget_max", "areas_wanted"]


def test_a_nameless_lead_is_asked_their_name_first_unless_they_declined():
    assert missing_fields(LeadFacts())[0] == "name"
    assert "name" not in missing_fields(LeadFacts(declined=frozenset({"name"})))
    assert "name" not in missing_fields(LeadFacts(name="Mia"))


def test_handoff_parts_must_be_specific():
    good = "Lead wants a 5% discount on Elm St"
    validate_parts(good, "Told the lead the price is set by the owner", "Call the lead about the offer")
    with pytest.raises(HandoffRejected):
        validate_parts("needs help", good, good)
    with pytest.raises(HandoffRejected):
        validate_parts(good, "x" * 5, good)
    with pytest.raises(HandoffRejected):
        validate_parts("unknown", good, good)


def test_handoff_priority():
    now = dt.datetime(2026, 12, 20, 11, 0, tzinfo=dt.UTC)
    assert compute_priority(HandoffCategory.COMPLAINT, "I smell gas in the flat", now, []) == HandoffPriority.URGENT
    soon = [now + dt.timedelta(minutes=30)]
    assert compute_priority(HandoffCategory.ACCESS_PROBLEM, "code fails", now, soon) == HandoffPriority.URGENT
    assert compute_priority(HandoffCategory.ACCESS_PROBLEM, "code fails", now, []) == HandoffPriority.NORMAL


def test_conversation_and_viewing_state_machines():
    assert_transition("BOT_ACTIVE", "AWAITING_HUMAN")
    with pytest.raises(IllegalConversationTransition):
        assert_transition("CLOSED", "HUMAN_ACTIVE")
    assert_viewing("AWAITING_STAFF", "OFFERS_SENT")
    with pytest.raises(IllegalTransition):
        assert_viewing("AWAITING_STAFF", "CONFIRMED")
    with pytest.raises(IllegalTransition):
        assert_viewing("CANCELLED", "AWAITING_STAFF")


def test_every_field_the_bot_may_ask_for_has_a_prompt_label():
    from apps.agent.domain.context import FIELD_LABELS
    from apps.people.domain.qualification import PRIORITY_FIELDS

    assert set(FIELD_LABELS) == {"name", *PRIORITY_FIELDS}
