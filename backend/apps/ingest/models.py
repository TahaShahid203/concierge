from django.db import models

from apps.core.fields import enum_check, enum_field
from apps.ingest.domain.enums import InboundEventStatus, Provider


class InboundEvent(models.Model):
    """Receipt for every validly signed webhook. Postgres is the durable truth, Redis only delivers."""

    provider = enum_field(Provider)
    provider_event_id = models.CharField(max_length=80)
    payload = models.JSONField()
    status = enum_field(InboundEventStatus, default=InboundEventStatus.RECEIVED)
    attempts = models.PositiveSmallIntegerField(default=0)
    next_attempt_at = models.DateTimeField(null=True, blank=True)
    last_error = models.TextField(blank=True)
    received_at = models.DateTimeField(auto_now_add=True, db_index=True)
    processed_at = models.DateTimeField(null=True, blank=True)
    message = models.ForeignKey(
        "conversations.Message", null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )

    class Meta:
        indexes = [models.Index(fields=["status", "received_at"], name="inbound_status_received")]
        constraints = [
            models.UniqueConstraint(fields=["provider", "provider_event_id"], name="inbound_event_unique"),
            enum_check("inbound_provider_valid", "provider", Provider),
            enum_check("inbound_status_valid", "status", InboundEventStatus),
        ]
