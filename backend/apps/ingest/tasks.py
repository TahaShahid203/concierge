import datetime as dt
from typing import Any

import structlog
from celery import shared_task
from django.db import transaction
from django.utils import timezone

from apps.ingest import services
from apps.ingest.domain.enums import InboundEventStatus
from apps.ingest.models import InboundEvent

log = structlog.get_logger()
MAX_ATTEMPTS = 8
BACKOFF = (5, 15, 45, 120, 240, 480, 600, 600)


@shared_task(bind=True, name="apps.ingest.tasks.ingest_event")
def ingest_event(self: Any, event_id: int) -> None:
    """Turn a receipt into a stored message. Retries, then goes DEAD (admin can replay)."""
    from apps.agent.tasks import run_turn

    event = InboundEvent.objects.get(pk=event_id)
    if event.status == InboundEventStatus.PROCESSED:
        return
    event.attempts += 1
    event.save(update_fields=["attempts"])
    try:
        with transaction.atomic():
            message = services.process_event(event)
            services.mark_event(event, InboundEventStatus.PROCESSED, message)
    except Exception as exc:
        log.exception("ingest_failed", event_id=event_id, attempt=event.attempts)
        if event.attempts >= MAX_ATTEMPTS:
            services.mark_event(event, InboundEventStatus.DEAD, error=repr(exc))
            return
        services.mark_event(event, InboundEventStatus.FAILED, error=repr(exc))
        raise self.retry(countdown=BACKOFF[min(event.attempts - 1, len(BACKOFF) - 1)], exc=exc) from exc
    if message is not None and not message.gate_outcome:
        from apps.conversations.models import Conversation

        conversation = Conversation.all_objects.get(pk=message.conversation_id)
        run_turn.apply_async(args=[conversation.pk], countdown=services.next_turn_countdown(conversation))


def enqueue_event(event_id: int) -> None:
    ingest_event.delay(event_id)


@shared_task(name="apps.ingest.tasks.sweep_stale_events")
def sweep_stale_events() -> int:
    """Redis may forget; Postgres does not. Re-queue receipts that sat unprocessed."""
    cutoff = timezone.now() - dt.timedelta(seconds=60)
    stale = InboundEvent.objects.filter(
        status__in=[InboundEventStatus.RECEIVED, InboundEventStatus.QUEUED], received_at__lte=cutoff
    ).values_list("id", flat=True)
    count = 0
    for event_id in stale:
        enqueue_event(event_id)
        count += 1
    return count


def replay_dead(event_ids: list[int] | None = None) -> int:
    qs = InboundEvent.objects.filter(status=InboundEventStatus.DEAD)
    if event_ids:
        qs = qs.filter(pk__in=event_ids)
    count = 0
    for event in qs:
        event.status, event.attempts, event.last_error = InboundEventStatus.RECEIVED, 0, ""
        event.save()
        enqueue_event(event.pk)
        count += 1
    return count
