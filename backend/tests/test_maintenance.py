import datetime as dt

import pytest
from django.utils import timezone

from apps.agent.llm.factory import set_client_for_tests
from apps.agent.llm.heuristic import HeuristicLLM
from apps.conversations import services as conv
from apps.conversations.domain.enums import HandoffCategory, HandoffRaisedBy
from apps.conversations.models import Conversation, ConversationSummary, Handoff, Message
from apps.conversations.summary import MIN_NEW_MESSAGES, summarise
from apps.core import tasks
from apps.ingest import services as ingest
from apps.ingest.models import InboundEvent
from apps.ingest.tasks import replay_dead, sweep_stale_events

pytestmark = pytest.mark.django_db(transaction=True)


def make_handoff(conversation, minutes_ago):
    handoff = conv.create_handoff(
        conversation,
        HandoffCategory.COMPLAINT,
        HandoffRaisedBy.BOT,
        lead_wants="Lead is upset about no callback",
        already_done="Apologised and explained",
        human_must_do="Call the lead back today",
    )
    Handoff.objects.filter(pk=handoff.pk).update(
        created_at=timezone.now() - dt.timedelta(minutes=minutes_ago * 2),
        due_at=timezone.now() - dt.timedelta(minutes=minutes_ago),
    )
    return handoff


def test_overdue_handoff_sends_one_holding_message_and_escalates_after_twice_the_due_time(conversation):
    make_handoff(conversation, minutes_ago=16)
    assert tasks.sweep_handoffs() == 1 and tasks.sweep_handoffs() == 0
    assert Message.objects.filter(body__contains="Thanks for your patience").count() == 1
    handoff = Handoff.objects.get()
    assert handoff.priority == "URGENT"  # past 2x the due time


def test_auto_close_leaves_unfinished_business_alone(conversation, lead, listing):
    from apps.viewings.models import ViewingRequest

    old = timezone.now() - dt.timedelta(days=20)
    Conversation.objects.filter(pk=conversation.pk).update(last_message_at=old)
    ViewingRequest.objects.create(conversation=conversation, lead=lead, listing=listing)
    assert tasks.auto_close() == 0
    ViewingRequest.objects.update(status="CANCELLED")
    assert tasks.auto_close() == 1
    assert Conversation.objects.get().status == "CLOSED"


def test_pending_sends_are_resent_after_a_crash(conversation):
    message = conv.create_outbound(conversation, "hello", send=False)
    Message.objects.filter(pk=message.pk).update(created_at=timezone.now() - dt.timedelta(minutes=2))
    assert tasks.resend_pending() == 1
    assert Message.objects.get(pk=message.pk).status in {"SENT", "DELIVERED"}


def test_stale_receipts_are_requeued_from_postgres(db):
    event, _ = ingest.receive(
        "SIMULATOR", "STALE1", {"MessageSid": "STALE1", "From": "whatsapp:+14155550123", "Body": "hi"}
    )
    InboundEvent.objects.filter(pk=event.pk).update(received_at=timezone.now() - dt.timedelta(minutes=5))
    set_client_for_tests(HeuristicLLM())
    try:
        assert sweep_stale_events() == 1
    finally:
        set_client_for_tests(None)
    assert InboundEvent.objects.get(pk=event.pk).status == "PROCESSED"


def test_dead_events_can_be_replayed(db):
    event, _ = ingest.receive(
        "SIMULATOR", "DEAD1", {"MessageSid": "DEAD1", "From": "whatsapp:+14155550123", "Body": "hi"}
    )
    InboundEvent.objects.filter(pk=event.pk).update(status="DEAD", attempts=8, last_error="boom")
    set_client_for_tests(HeuristicLLM())
    try:
        assert replay_dead() == 1
    finally:
        set_client_for_tests(None)
    assert InboundEvent.objects.get(pk=event.pk).status == "PROCESSED"


def test_flood_is_throttled_and_flagged(db, settings):
    settings.AGENT = {**settings.AGENT, "FLOOD_MESSAGES_PER_MINUTE": 3}
    set_client_for_tests(HeuristicLLM())
    try:
        for i in range(6):
            event, _ = ingest.receive(
                "SIMULATOR", f"F{i}", {"MessageSid": f"F{i}", "From": "whatsapp:+14155550123", "Body": f"hello {i}"}
            )
            from apps.ingest.tasks import ingest_event

            ingest_event.run(event.pk)
    finally:
        set_client_for_tests(None)
    assert Handoff.objects.get().category == "FLOOD_THROTTLED"
    assert Message.objects.filter(gate_outcome="THROTTLED").exists()


def test_long_conversations_get_a_rolling_summary_without_prices(conversation):
    base = timezone.now() - dt.timedelta(hours=2)
    for i in range(40):
        Message.objects.create(
            conversation=conversation,
            direction="INBOUND" if i % 2 == 0 else "OUTBOUND",
            sender="LEAD" if i % 2 == 0 else "BOT",
            body=f"message number {i} about the garden flat",
            created_at=base + dt.timedelta(minutes=i),
            gate_outcome="HANDLED",
        )
    set_client_for_tests(HeuristicLLM())
    try:
        assert summarise(conversation) is True
        first = ConversationSummary.objects.get()
        assert first.through_message is not None and first.source == "MODEL"
        assert summarise(conversation) is False  # nothing new outside the window
        assert tasks.sweep_summaries() == 0
    finally:
        set_client_for_tests(None)
    assert MIN_NEW_MESSAGES == 6


def test_unanswered_messages_are_requeued_when_redis_forgot_the_turn(conversation, monkeypatch):
    """Found by the chaos test: a stored message whose run_turn task was lost must still be answered."""
    from apps.agent.tasks import run_turn, sweep_unhandled

    queued = []
    monkeypatch.setattr(run_turn, "apply_async", lambda **kwargs: queued.append(kwargs["args"]))
    old = timezone.now() - dt.timedelta(minutes=5)
    Message.objects.create(conversation=conversation, direction="INBOUND", sender="LEAD", body="hi", created_at=old)
    Message.objects.create(conversation=conversation, direction="INBOUND", sender="LEAD", body="again", created_at=old)
    fresh = Conversation.objects.create(lead=conversation.lead.__class__.objects.create(phone_number="+14155550444"))
    Message.objects.create(
        conversation=fresh, direction="INBOUND", sender="LEAD", body="just now", created_at=timezone.now()
    )
    assert sweep_unhandled() == 1  # one conversation, and the brand-new message is left alone
    assert queued == [[conversation.pk]]
