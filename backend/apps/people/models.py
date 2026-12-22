from __future__ import annotations

from typing import Any

from django.contrib.auth.base_user import AbstractBaseUser, BaseUserManager
from django.contrib.auth.models import PermissionsMixin
from django.contrib.postgres.fields import ArrayField
from django.db import models

from apps.core.fields import enum_check, enum_field
from apps.core.models import AppendOnlyModel, SoftDeleteModel
from apps.people.domain.enums import ConsentEventType, Qualification, Timeline


class StaffManager(BaseUserManager["Staff"]):
    def get_queryset(self) -> models.QuerySet[Staff]:
        return super().get_queryset().filter(deleted_at__isnull=True)

    def create_user(self, email: str, password: str | None = None, **extra: Any) -> Staff:
        user = self.model(email=self.normalize_email(email), **extra)
        user.set_password(password)
        user.save()
        return user

    def create_superuser(self, email: str, password: str | None = None, **extra: Any) -> Staff:
        extra.setdefault("is_superuser", True)
        extra.setdefault("is_staff", True)
        return self.create_user(email, password, **extra)


class Staff(SoftDeleteModel, AbstractBaseUser, PermissionsMixin):
    """A human agent. No roles: every staff member can do everything and is accountable."""

    email = models.EmailField(unique=True)
    name = models.CharField(max_length=120)
    display_name = models.CharField(max_length=60, blank=True)
    public_phone = models.CharField(max_length=32, blank=True)
    public_email = models.EmailField(blank=True)
    share_contact_with_leads = models.BooleanField(
        default=False, help_text="When on, the bot may share the public phone/email with leads."
    )
    is_staff = models.BooleanField(default=True, help_text="Lets a superuser open the admin.")
    is_active = models.BooleanField(default=True)

    objects = StaffManager()  # type: ignore[misc]
    all_objects = models.Manager()  # type: ignore[misc]

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = ["name"]

    class Meta(SoftDeleteModel.Meta):
        verbose_name_plural = "staff"

    def __str__(self) -> str:
        return self.display_name or self.name


class Lead(SoftDeleteModel):
    phone_number = models.CharField(
        max_length=20, help_text="E.164 format, e.g. +14155550123 (country code, no spaces)."
    )
    name = models.CharField(max_length=120, blank=True)
    email = models.EmailField(blank=True)
    budget_min = models.BigIntegerField(null=True, blank=True, help_text="Minor currency units (cents).")
    budget_max = models.BigIntegerField(null=True, blank=True, help_text="Minor currency units (cents).")
    bedrooms_min = models.PositiveSmallIntegerField(null=True, blank=True)
    areas_wanted = models.ManyToManyField("catalog.Area", blank=True, related_name="leads")
    timeline = enum_field(Timeline, blank=True)
    qualification = enum_field(Qualification, default=Qualification.NEW)
    qualification_reason = models.CharField(
        max_length=200, blank=True, help_text="Why the status is UNQUALIFIED (staff label)."
    )
    is_opted_out = models.BooleanField(default=False)
    crm_external_id = models.CharField(max_length=80, blank=True)
    form_sent_at = models.DateTimeField(null=True, blank=True)
    asked_counts = models.JSONField(default=dict, help_text="Field name -> times the bot asked.")
    declined_fields = ArrayField(models.CharField(max_length=40), default=list, blank=True)
    facts_updated_at = models.DateTimeField(null=True, blank=True)

    class Meta(SoftDeleteModel.Meta):
        constraints = [
            models.UniqueConstraint(
                fields=["phone_number"],
                condition=models.Q(deleted_at__isnull=True),
                name="lead_phone_unique_alive",
            ),
            models.CheckConstraint(
                condition=models.Q(budget_min__isnull=True)
                | models.Q(budget_max__isnull=True)
                | models.Q(budget_max__gte=models.F("budget_min")),
                name="lead_budget_max_gte_min",
            ),
            models.CheckConstraint(
                condition=models.Q(timeline__in=[*(t.value for t in Timeline), ""]),
                name="lead_timeline_valid",
            ),
            enum_check("lead_qualification_valid", "qualification", Qualification),
        ]

    def __str__(self) -> str:
        return self.name or self.phone_number


class ConsentEvent(AppendOnlyModel):
    """Opt-out history keyed by phone number so it survives soft-deleting the lead."""

    phone_number = models.CharField(max_length=64, db_index=True)
    lead = models.ForeignKey(Lead, null=True, on_delete=models.SET_NULL, related_name="+")
    event_type = enum_field(ConsentEventType)
    keyword = models.CharField(max_length=40, blank=True)
    message = models.ForeignKey("conversations.Message", null=True, on_delete=models.SET_NULL, related_name="+")
    source = models.CharField(
        max_length=10, default="LEAD", help_text="LEAD: they texted a keyword. STAFF: a teammate recorded it."
    )
    recorded_by = models.ForeignKey("people.Staff", null=True, on_delete=models.SET_NULL, related_name="+")
    reason = models.CharField(max_length=200, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [enum_check("consentevent_type_valid", "event_type", ConsentEventType)]
