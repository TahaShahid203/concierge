"""Read load-test timings straight from the database (no API polling that would distort the test)."""

from __future__ import annotations

import json
import statistics
from typing import Any

from django.core.management.base import BaseCommand

from apps.conversations.models import Message


class Command(BaseCommand):
    help = "Report reply timings for messages whose provider id starts with a prefix."

    def add_arguments(self, parser: Any) -> None:
        parser.add_argument("prefix")

    def handle(self, *args: Any, **options: Any) -> None:
        inbound = list(Message.objects.filter(provider_message_id__startswith=options["prefix"], direction="INBOUND"))
        waits, sent = [], 0
        for message in inbound:
            reply = (
                Message.objects.filter(conversation_id=message.conversation_id, direction="OUTBOUND", id__gt=message.id)
                .order_by("id")
                .first()
            )
            if reply:
                waits.append((reply.created_at - message.created_at).total_seconds())
                sent += reply.status in {"SENT", "DELIVERED", "READ"}
        ordered = sorted(waits)

        def pct(q: float) -> float:
            return round(ordered[min(int(len(ordered) * q), len(ordered) - 1)], 2) if ordered else 0.0

        self.stdout.write(
            json.dumps(
                {
                    "inbound": len(inbound),
                    "answered": len(waits),
                    "delivered_by_send_worker": sent,
                    "reply_ready_p50_s": round(statistics.median(ordered), 2) if ordered else 0.0,
                    "p95_s": pct(0.95),
                    "max_s": pct(1.0),
                }
            )
        )
