"""The ONE function that delivers an outbound message. Every rule about whether we may send lives here."""

from __future__ import annotations

import datetime as dt

import structlog
from django.db import transaction
from django.utils import timezone

from apps.conversations.channels import ChannelPermanentError, ChannelTransientError, get_channel
from apps.conversations.domain.enums import ContentType, Direction, MessageStatus
from apps.conversations.models import Message
from apps.realtime.events import publish

log = structlog.get_logger()
WINDOW = dt.timedelta(hours=24)


class NotYet(Exception):
    """An earlier reply is still in flight; try again shortly so replies stay in order."""


def _fail(message: Message, code: str, detail: str) -> Message:
    message.status = MessageStatus.FAILED
    message.error = f"{code}: {detail}"
    message.save(update_fields=["status", "error"])
    publish("message.created", {"conversation_id": message.conversation_id, "message_id": message.pk, "failed": True})
    publish("health.tick", {"send_failed": message.pk})
    log.warning("send_failed", message_id=message.pk, code=code, detail=detail)
    return message


def deliver(message_id: int, *, allow_opted_out: bool = False) -> Message:
    """Send one PENDING message, or explain precisely why it was not sent."""
    with transaction.atomic():
        message = Message.objects.select_for_update().select_related("conversation__lead").get(pk=message_id)
        if message.direction != Direction.OUTBOUND or message.status != MessageStatus.PENDING:
            return message
        earlier = Message.objects.filter(
            conversation=message.conversation,
            direction=Direction.OUTBOUND,
            status=MessageStatus.PENDING,
            pk__lt=message.pk,
        ).exists()
        if earlier:
            raise NotYet
        lead = message.conversation.lead
        if lead.is_opted_out and not allow_opted_out and not (message.payload or {}).get("allow_opted_out"):
            return _fail(message, "OPTED_OUT", "The lead opted out; nothing may be sent.")
        last_inbound = message.conversation.last_inbound_at
        if message.content_type != ContentType.FORM_REQUEST and (
            last_inbound is None or timezone.now() - last_inbound > WINDOW
        ):
            return _fail(
                message,
                "WINDOW_CLOSED",
                "WhatsApp only allows free-form replies within 24 hours of the lead's last message.",
            )
        message.send_attempts += 1
        message.save(update_fields=["send_attempts"])

    try:
        provider_id = get_channel().send_text(lead.phone_number, message.body)
    except ChannelTransientError as exc:
        if message.send_attempts >= 5:
            return _fail(message, "SEND_RETRIES_EXHAUSTED", str(exc))
        raise
    except ChannelPermanentError as exc:
        return _fail(message, f"PROVIDER_{exc.code}", str(exc))

    message.provider_message_id = provider_id
    message.status = MessageStatus.SENT
    message.save(update_fields=["provider_message_id", "status"])
    publish("message.created", {"conversation_id": message.conversation_id, "message_id": message.pk})
    return message


def apply_status_callback(provider_message_id: str, status: MessageStatus) -> bool:
    """Delivery receipts only ever move a message forward (SENT -> DELIVERED -> READ)."""
    from apps.conversations.domain.enums import MESSAGE_STATUS_ORDER

    message = Message.objects.filter(provider_message_id=provider_message_id).first()
    if message is None:
        return False
    if status == MessageStatus.FAILED:
        if message.status in (MessageStatus.PENDING, MessageStatus.SENT):
            message.status = MessageStatus.FAILED
            message.save(update_fields=["status"])
            return True
        return False
    current = MESSAGE_STATUS_ORDER.get(MessageStatus(message.status), -1)
    if MESSAGE_STATUS_ORDER.get(status, -1) <= current:
        return False
    message.status = status
    message.save(update_fields=["status"])
    publish("message.created", {"conversation_id": message.conversation_id, "message_id": message.pk})
    return True
