import random
import uuid
from typing import Any

import structlog
from celery import shared_task
from django.conf import settings

from apps.agent.domain.enums import ErrorCode, Trigger
from apps.agent.llm import resilience

log = structlog.get_logger()


@shared_task(name="apps.agent.tasks.run_turn")
def run_turn(conversation_id: int, trigger: str = Trigger.INBOUND_MESSAGES.value, attempt: int = 1) -> str:
    """One agent turn. A provider failure re-queues the WHOLE batch with backoff (3 attempts)."""
    from apps.agent import pipeline

    cfg = settings.AGENT
    if resilience.is_open():
        if resilience.open_for_how_long() > cfg["CIRCUIT_HANDOFF_AFTER_SECONDS"]:
            from apps.agent import state
            from apps.conversations.models import Conversation

            batch = state.unhandled_batch(Conversation.all_objects.get(pk=conversation_id))
            pipeline.handoff_ai_unavailable(conversation_id, ErrorCode.CIRCUIT_OPEN, len(batch))
            return "CIRCUIT_HANDOFF"
        run_turn.apply_async(args=[conversation_id, trigger, attempt], countdown=20)
        return "CIRCUIT_WAIT"
    if trigger == Trigger.INBOUND_MESSAGES.value:
        from django.utils import timezone

        from apps.conversations.models import Conversation

        due = Conversation.all_objects.filter(pk=conversation_id).values_list("turn_due_at", flat=True).first()
        if due and due > timezone.now():  # debounce: more messages may still be coming
            run_turn.apply_async(
                args=[conversation_id, trigger, attempt], countdown=(due - timezone.now()).total_seconds()
            )
            return "NOT_DUE"
    try:
        outcome = pipeline.run_conversation_turn(conversation_id, Trigger(trigger), attempt)
    except pipeline.LLMFailure as failure:
        if attempt >= 3:
            from apps.agent import state
            from apps.conversations.models import Conversation

            batch = state.unhandled_batch(Conversation.all_objects.get(pk=conversation_id))
            pipeline.handoff_ai_unavailable(conversation_id, failure.code, len(batch))
            return "AI_UNAVAILABLE"
        backoff = cfg["LLM_BACKOFF_SECONDS"][attempt - 1] * random.uniform(0.8, 1.2)  # noqa: S311
        countdown = max(backoff, failure.retry_after or 0)
        run_turn.apply_async(args=[conversation_id, trigger, attempt + 1], countdown=countdown)
        return "RETRY"
    _chase_leftovers(conversation_id, outcome.name)
    return outcome.name


def _chase_leftovers(conversation_id: int, outcome: str) -> None:
    """Messages that arrived while a run held the lease get their own follow-up run."""
    if outcome in {"NOT_BOT_ACTIVE", "BLOCKED_BY_CHECK"}:
        return
    from apps.agent import state
    from apps.conversations.models import Conversation

    conversation = Conversation.all_objects.get(pk=conversation_id)
    if state.unhandled_batch(conversation) and conversation.status == "BOT_ACTIVE":
        run_turn.apply_async(args=[conversation_id], countdown=settings.AGENT["QUIET_PERIOD_SECONDS"])


@shared_task(name="apps.agent.tasks.sweep_lost_runs")
def sweep_lost_runs() -> int:
    from apps.agent.pipeline import sweep_lost_runs as sweep

    return sweep()


@shared_task(name="apps.agent.tasks.sweep_unhandled")
def sweep_unhandled() -> int:
    """Redis may forget a queued turn (crash, restart). Postgres remembers every unanswered message, so
    re-queue a turn for any conversation that still has one past the grace period. Safe to repeat: the
    lease and the 'unhandled messages exist' check make duplicate turns no-ops."""
    import datetime as dt

    from django.utils import timezone

    from apps.conversations.models import Message

    grace = settings.AGENT["QUIET_PERIOD_SECONDS"] + settings.AGENT["LLM_TIMEOUT_SECONDS"] + 15
    cutoff = timezone.now() - dt.timedelta(seconds=grace)
    stuck = (
        Message.objects.filter(
            direction="INBOUND",
            handled_by_run__isnull=True,
            gate_outcome="",
            created_at__lte=cutoff,
            conversation__status="BOT_ACTIVE",
            conversation__deleted_at__isnull=True,
        )
        .values_list("conversation_id", flat=True)
        .distinct()
    )
    count = 0
    for conversation_id in stuck:
        run_turn.apply_async(args=[conversation_id])
        count += 1
    return count


@shared_task(name="apps.agent.tasks.run_staff_assistant", bind=True, max_retries=90)
def run_staff_assistant(self: Any, message_id: int) -> int | None:
    """One turn at a time per staff member, in order, so quick follow-ups never see a half-finished history."""
    from django.core.cache import cache

    from apps.agent.models import StaffChatMessage
    from apps.agent.staff_assistant.runner import run_staff_turn

    message = StaffChatMessage.objects.filter(pk=message_id, role="USER").first()
    if message is None:
        return None
    key = f"staff-assistant:{message.staff_id}"
    token = uuid.uuid4().hex
    if not cache.add(key, token, timeout=240):
        raise self.retry(countdown=2)
    try:
        if StaffChatMessage.objects.filter(reply_to_id=message_id).exists():
            return None  # this question already has its reply (duplicate delivery)
        return run_staff_turn(message_id).pk
    finally:
        if cache.get(key) == token:
            cache.delete(key)
