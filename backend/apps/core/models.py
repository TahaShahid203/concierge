from __future__ import annotations

from typing import Any

from django.conf import settings
from django.db import models
from django.utils import timezone

from apps.core.domain.enums import AuditAction
from apps.core.fields import enum_check, enum_field


class TimestampedModel(models.Model):
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class AliveManager(models.Manager[Any]):
    """Default manager: hides soft-deleted rows."""

    def get_queryset(self) -> models.QuerySet[Any]:
        return super().get_queryset().filter(deleted_at__isnull=True)


class SoftDeleteModel(TimestampedModel):
    """Rows are hidden, never removed. Cascades run in service functions, not signals."""

    deleted_at = models.DateTimeField(null=True, blank=True, db_index=True)

    objects = AliveManager()
    all_objects = models.Manager()  # noqa: DJ012

    class Meta:
        abstract = True
        base_manager_name = "all_objects"

    @property
    def is_deleted(self) -> bool:
        return self.deleted_at is not None

    def mark_deleted(self) -> None:
        """Low-level flag. Use the service layer so dependent rows are handled too."""
        self.deleted_at = timezone.now()
        self.save(update_fields=["deleted_at", "updated_at"])


class AppendOnlyModel(models.Model):
    """Audit-style rows: existing rows may not be saved again or deleted through the ORM."""

    class Meta:
        abstract = True

    def save(self, *args: Any, **kwargs: Any) -> None:
        if not self._state.adding:
            raise RuntimeError(f"{type(self).__name__} rows are append-only")
        super().save(*args, **kwargs)

    def delete(self, *args: Any, **kwargs: Any) -> tuple[int, dict[str, int]]:
        raise RuntimeError(f"{type(self).__name__} rows are append-only")


class AuditEntry(AppendOnlyModel):
    """Who did what in the UI. Written by the service layer for every create/update/delete."""

    staff = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    action = enum_field(AuditAction)
    model = models.CharField(max_length=80, help_text="Model class name, e.g. Listing.")
    object_id = models.CharField(max_length=64)
    changes = models.JSONField(default=dict, help_text="Field -> [old, new] for updates.")
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        indexes = [models.Index(fields=["model", "object_id"])]
        constraints = [enum_check("auditentry_action_valid", "action", AuditAction)]


class AgencySettings(models.Model):
    """Singleton (pk=1). Prompts and timers read from here; agency.yaml is only the seed."""

    agency_name = models.CharField(max_length=120, default="Maple & Co")
    tone = models.CharField(max_length=200, default="warm, professional and direct")
    timezone = models.CharField(max_length=64, default="America/Chicago")
    business_hours = models.JSONField(
        default=dict,
        help_text='Per weekday [open, close] in local time, e.g. {"mon": ["09:00", "17:00"]}.',
    )
    handoff_due_minutes = models.PositiveSmallIntegerField(default=15)
    viewing_staff_due_minutes = models.PositiveSmallIntegerField(default=120)
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name_plural = "agency settings"
        constraints = [models.CheckConstraint(condition=models.Q(pk=1), name="agencysettings_singleton")]

    def save(self, *args: Any, **kwargs: Any) -> None:
        self.pk = 1
        super().save(*args, **kwargs)

    @classmethod
    def load(cls) -> AgencySettings:
        obj, _ = cls.objects.get_or_create(pk=1, defaults={"business_hours": DEFAULT_HOURS})
        return obj


DEFAULT_HOURS = {day: ["09:00", "17:00"] for day in ("mon", "tue", "wed", "thu", "fri")} | {"sat": ["10:00", "14:00"]}
