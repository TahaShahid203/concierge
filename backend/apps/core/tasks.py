"""Scheduled maintenance. Postgres is the source of truth: every sweeper reads state and acts once."""

from __future__ import annotations

import datetime as dt

import structlog
from celery import shared_task
from django.conf import settings
from django.utils import timezone

log = structlog.get_logger()


@shared_task(name="apps.core.tasks.sweep_viewings")
def sweep_viewings() -> dict[str, int]:
    from apps.viewings import services

    return {
        "expired": services.sweep_expired(),
        "reminders": services.sweep_reminders(),
        "overdue": services.sweep_overdue(),
    }


@shared_task(name="apps.core.tasks.sweep_handoffs")
def sweep_handoffs() -> int:
    """Overdue handoff: flag it, send ONE 'thanks for your patience', escalate to URGENT after 2x due."""
    from apps.conversations.domain.enums import ConversationStatus, HandoffPriority
    from apps.conversations.models import Handoff
    from apps.conversations.services import create_outbound
    from apps.realtime.events import publish

    now = timezone.now()
    count = 0
    for handoff in Handoff.objects.filter(resolved_at__isnull=True, due_at__lte=now).select_related("conversation"):
        conversation = handoff.conversation
        if handoff.overdue_notified_at is None and conversation.status == ConversationStatus.AWAITING_HUMAN:
            handoff.overdue_notified_at = now
            last = conversation.last_inbound_at
            if last and now - last < dt.timedelta(hours=24):
                create_outbound(
                    conversation,
                    "Thanks for your patience, a team member will reply as soon as possible.",
                    is_system_notice=True,
                )
            count += 1
        if (
            handoff.due_at
            and now >= handoff.due_at + (handoff.due_at - handoff.created_at)
            and handoff.priority != HandoffPriority.URGENT
        ):
            handoff.priority = HandoffPriority.URGENT
        handoff.save()
        publish(
            "handoff.created", {"conversation_id": handoff.conversation_id, "handoff_id": handoff.pk, "overdue": True}
        )
    return count


@shared_task(name="apps.core.tasks.auto_close")
def auto_close() -> int:
    """Close long-silent conversations, but never ones with an open request or handoff."""
    from apps.conversations.domain.enums import ConversationStatus
    from apps.conversations.models import Conversation
    from apps.conversations.services import close_conversation, open_handoff
    from apps.viewings.domain.enums import OPEN_REQUEST_STATUSES
    from apps.viewings.models import ViewingRequest

    cutoff = timezone.now() - dt.timedelta(days=settings.AUTO_CLOSE_DAYS)
    closed = 0
    for conversation in Conversation.objects.filter(status=ConversationStatus.BOT_ACTIVE, last_message_at__lt=cutoff):
        if (
            open_handoff(conversation)
            or ViewingRequest.objects.filter(
                conversation=conversation, status__in=[s.value for s in OPEN_REQUEST_STATUSES]
            ).exists()
        ):
            continue
        close_conversation(conversation)
        closed += 1
    return closed


@shared_task(name="apps.core.tasks.resend_pending")
def resend_pending() -> int:
    """Crash between commit and send leaves PENDING rows; re-send them (at-least-once, by design)."""
    from apps.conversations.domain.enums import Direction, MessageStatus
    from apps.conversations.models import Message
    from apps.conversations.tasks import schedule_send

    cutoff = timezone.now() - dt.timedelta(seconds=30)
    count = 0
    for message in Message.objects.filter(
        direction=Direction.OUTBOUND, status=MessageStatus.PENDING, created_at__lte=cutoff, send_attempts__lt=5
    ):
        schedule_send(message.pk, message.body, paced=False)
        count += 1
    return count


@shared_task(name="apps.core.tasks.sweep_summaries")
def sweep_summaries() -> int:
    from apps.conversations.models import Conversation
    from apps.conversations.summary import conversations_needing_summary, summarise

    done = 0
    for conversation_id in conversations_needing_summary():
        done += summarise(Conversation.all_objects.get(pk=conversation_id))
    return done


@shared_task(name="apps.core.tasks.summarise_now")
def summarise_now(conversation_id: int) -> bool:
    from apps.conversations.models import Conversation
    from apps.conversations.summary import summarise

    return summarise(Conversation.all_objects.get(pk=conversation_id), force=True)
