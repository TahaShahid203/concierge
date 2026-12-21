"""Live updates. Events are small notifications, published only after the transaction commits,
so a client can never see an event for data that was rolled back."""

from __future__ import annotations

from typing import Any

import structlog
from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer
from django.db import transaction

log = structlog.get_logger()
STAFF_GROUP = "staff"


def conversation_group(conversation_id: int | str) -> str:
    return f"conversation.{conversation_id}"


def simulator_group(phone_number: str) -> str:
    return "sim." + "".join(c for c in phone_number if c.isalnum())


def publish(event: str, data: dict[str, Any], groups: list[str] | None = None) -> None:
    targets = groups or [STAFF_GROUP]

    def _send() -> None:
        layer = get_channel_layer()
        if layer is None:
            return
        for group in targets:
            try:
                async_to_sync(layer.group_send)(group, {"type": "notify", "event": event, "data": data})
            except Exception:  # a dead socket must never break a business transaction
                log.warning("realtime_publish_failed", event=event, group=group)

    transaction.on_commit(_send)
