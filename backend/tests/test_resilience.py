"""Failure paths: provider outages, retries, circuit breaker, fallback handoff, handoff-never-fails."""

import pytest
from django.core.cache import cache

from apps.agent.domain.enums import ErrorCode
from apps.agent.llm import resilience
from apps.agent.llm.base import LLMError
from apps.agent.llm.factory import set_client_for_tests
from apps.agent.llm.fake import ScriptedLLM, call, turn
from apps.agent.llm.heuristic import HeuristicLLM
from apps.agent.models import AgentRun
from apps.agent.tasks import run_turn
from apps.conversations.models import Handoff, Message
from tests.helpers import post_simulator

pytestmark = pytest.mark.django_db(transaction=True)
PHONE = "+14155550123"


@pytest.fixture(autouse=True)
def clean():
    cache.clear()
    yield
    set_client_for_tests(None)
    cache.clear()


class Down:
    def __init__(self, code=ErrorCode.PROVIDER_5XX):
        self.calls = 0
        self.code = code

    def complete(self, request):
        self.calls += 1
        raise LLMError(self.code, "provider down")


def test_provider_outage_retries_whole_batch_three_times_then_hands_off_with_a_specific_reason():
    down = Down()
    set_client_for_tests(down)
    post_simulator("S1", PHONE, "looking for a 2 bed under 400k")
    assert down.calls == 3  # attempts 1, 2 and 3
    handoff = Handoff.objects.get()
    assert handoff.category == "AI_UNAVAILABLE" and handoff.raised_by == "SYSTEM"
    assert "PROVIDER_5XX" in handoff.already_done and "1 message" in handoff.lead_wants
    assert Message.objects.filter(direction="OUTBOUND", body__contains="having trouble answering").exists()
    assert AgentRun.objects.filter(outcome="ERROR", error_code="PROVIDER_5XX").count() == 3


def test_recovery_on_a_later_attempt_answers_normally(listing):
    class Flaky:
        n = 0

        def complete(self, request):
            Flaky.n += 1
            if Flaky.n == 1:
                raise LLMError(ErrorCode.PROVIDER_RATE_LIMIT, "slow down", retry_after=0)
            return HeuristicLLM().complete(request)

    set_client_for_tests(Flaky())
    post_simulator("S1", PHONE, "looking for a 2 bed under 400k")
    assert not Handoff.objects.exists()
    assert Message.objects.filter(direction="OUTBOUND", body__contains="Here is what I found").exists()


def test_circuit_breaker_opens_after_consecutive_failures_and_closes_on_success():
    for _ in range(5):
        resilience.record_failure()
    assert resilience.is_open()
    resilience.record_success()
    assert not resilience.is_open()


def test_open_circuit_defers_work_instead_of_burning_retries(conversation, monkeypatch):
    deferred = []
    monkeypatch.setattr(run_turn, "apply_async", lambda **kwargs: deferred.append(kwargs))  # eager mode would recurse
    for _ in range(5):
        resilience.record_failure()
    Message.objects.create(
        conversation=conversation, direction="INBOUND", sender="LEAD", body="hi", created_at=conversation.created_at
    )
    assert run_turn.run(conversation.pk) == "CIRCUIT_WAIT"
    assert not AgentRun.objects.exists() and deferred[0]["countdown"] == 20


def test_circuit_open_for_over_five_minutes_hands_off_new_messages(conversation):
    import time

    for _ in range(5):
        resilience.record_failure()
    cache.set(resilience.OPENED_AT, time.time() - 400)
    Message.objects.create(
        conversation=conversation, direction="INBOUND", sender="LEAD", body="hi", created_at=conversation.created_at
    )
    assert run_turn.run(conversation.pk) == "CIRCUIT_HANDOFF"
    assert Handoff.objects.get().category == "AI_UNAVAILABLE"


def test_generic_handoff_summary_is_rejected_then_code_writes_a_specific_one(conversation):
    """A handoff must never fail because of its summary, and never contains generic text."""
    generic = call(
        "handoff_to_human", category="COMPLAINT", lead_wants="needs help", already_done="n/a", human_must_do="unknown"
    )
    decl = turn(call("declare_intents", intents=[{"type": "COMPLAINT"}]))
    final = turn(
        call(
            "final_answer",
            messages=["I'm sorry to hear that."],
            dispositions=[{"intent": "COMPLAINT", "status": "HANDED_OFF"}],
        )
    )
    set_client_for_tests(ScriptedLLM([decl, turn(generic), turn(generic), final]))
    post_simulator("S1", PHONE, "This is unacceptable, nobody has called me back")
    handoff = Handoff.objects.get()
    assert handoff.category == "COMPLAINT" and "unacceptable" in handoff.lead_wants
    assert "needs help" not in handoff.lead_wants and len(handoff.human_must_do) >= 20


def test_tool_call_cap_and_unknown_tools_do_not_crash_the_turn(listing):
    spam = [turn(call("declare_intents", intents=[{"type": "LISTING_SEARCH"}]))]
    spam += [turn(call("nonexistent_tool", x=1)) for _ in range(3)]
    spam += [
        turn(
            call(
                "final_answer",
                messages=["Let me look into that."],
                dispositions=[{"intent": "LISTING_SEARCH", "status": "ASKED_CLARIFICATION"}],
            )
        )
    ]
    set_client_for_tests(ScriptedLLM([*spam, spam[-1]]))
    post_simulator("S1", PHONE, "find me something?")
    from apps.agent.models import ToolCall

    assert (
        ToolCall.objects.filter(
            tool_name="nonexistent_tool", status="REJECTED", rejection_reason="UNKNOWN_TOOL"
        ).count()
        == 3
    )


def test_tools_are_refused_until_intents_are_declared():
    skip = turn(call("search_listings", max_price=400000))
    decl = turn(call("declare_intents", intents=[{"type": "LISTING_SEARCH"}]))
    final = turn(
        call(
            "final_answer",
            messages=["Is there a price range you have in mind?"],
            dispositions=[{"intent": "LISTING_SEARCH", "status": "ASKED_CLARIFICATION"}],
        )
    )
    set_client_for_tests(ScriptedLLM([skip, decl, final]))
    post_simulator("S1", PHONE, "show me flats")
    from apps.agent.models import ToolCall

    first = ToolCall.objects.order_by("seq").first()
    assert first.tool_name == "search_listings" and first.rejection_reason == "INTENTS_REQUIRED"
