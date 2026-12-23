from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from apps.catalog.models import Area
from apps.catalog.services import cheapest_available_price
from apps.core.domain.money import to_cents
from apps.core.services import write_audit
from apps.people.domain.enums import ConsentEventType, Timeline
from apps.people.domain.phone import normalize_phone
from apps.people.domain.qualification import LeadFacts, compute_qualification, missing_fields
from apps.people.models import ConsentEvent, Lead

BUDGET_FLOOR = settings.AGENT["BUDGET_FLOOR"]
STALE_AFTER_DAYS = 30


@dataclass
class LeadUpdateRejected(Exception):
    code: str
    message: str

    def __str__(self) -> str:
        return f"{self.code}: {self.message}"


def get_or_create_lead(raw_phone: str, profile_name: str = "") -> tuple[Lead, bool]:
    phone = normalize_phone(raw_phone)
    lead = Lead.objects.filter(phone_number=phone).first()
    if lead:
        return lead, False
    latest = ConsentEvent.objects.filter(phone_number=phone).order_by("-id").first()
    opted_out = bool(latest and latest.event_type == ConsentEventType.OPT_OUT)
    return Lead.objects.create(phone_number=phone, name=profile_name[:120], is_opted_out=opted_out), True


def lead_facts(lead: Lead) -> LeadFacts:
    return LeadFacts(
        budget_max=lead.budget_max // 100 if lead.budget_max else None,
        bedrooms_min=lead.bedrooms_min,
        areas_wanted=tuple(lead.areas_wanted.values_list("slug", flat=True)),
        timeline=lead.timeline,
        name=lead.name,
        declined=frozenset(lead.declined_fields),
    )


def recompute_qualification(lead: Lead) -> None:
    cheapest = cheapest_available_price()
    status, reason = compute_qualification(lead_facts(lead), cheapest // 100 if cheapest else None)
    changed = status != lead.qualification or reason != lead.qualification_reason
    lead.qualification, lead.qualification_reason = status, reason
    lead.save(update_fields=["qualification", "qualification_reason", "updated_at"])
    if changed:
        from apps.realtime.events import publish

        publish("conversation.updated", {"lead_id": lead.pk})


def facts_are_stale(lead: Lead) -> bool:
    if not lead.facts_updated_at:
        return False
    return (timezone.now() - lead.facts_updated_at).days >= STALE_AFTER_DAYS


@transaction.atomic
def apply_lead_update(
    lead: Lead,
    *,
    name: str | None = None,
    email: str | None = None,
    budget_min: int | None = None,
    budget_max: int | None = None,
    bedrooms_min: int | None = None,
    areas: list[str] | None = None,
    timeline: str | None = None,
    declined: list[str] | None = None,
) -> dict[str, Any]:
    """Validate and apply facts (whole currency units). Used by the tool, the form and the staff UI."""
    changes: dict[str, Any] = {}
    if budget_max is not None:
        if budget_max < BUDGET_FLOOR:
            raise LeadUpdateRejected(
                "BUDGET_IMPLAUSIBLE", f"{budget_max} looks too low; ask the lead to confirm the amount"
            )
        changes["budget_max"] = to_cents(budget_max)
    if budget_min is not None:
        if budget_min < 0:
            raise LeadUpdateRejected("INVALID_VALUE", "budget_min cannot be negative")
        changes["budget_min"] = to_cents(budget_min)
    new_min = changes.get("budget_min", lead.budget_min)
    new_max = changes.get("budget_max", lead.budget_max)
    if new_min is not None and new_max is not None and new_max < new_min:
        raise LeadUpdateRejected("INVALID_VALUE", "budget_max cannot be below budget_min")
    if bedrooms_min is not None:
        if not 0 <= bedrooms_min <= 20:
            raise LeadUpdateRejected("INVALID_VALUE", "bedrooms_min must be between 0 and 20")
        changes["bedrooms_min"] = bedrooms_min
    if timeline is not None:
        if timeline not in {t.value for t in Timeline}:
            raise LeadUpdateRejected("INVALID_VALUE", f"timeline must be one of {[t.value for t in Timeline]}")
        changes["timeline"] = timeline
    if name is not None:
        changes["name"] = name.strip()[:120]
    if email is not None:
        if email and "@" not in email:
            raise LeadUpdateRejected("INVALID_VALUE", "email is not valid")
        changes["email"] = email.strip()
    area_objs: list[Area] = []
    if areas is not None:
        area_objs = list(Area.objects.filter(slug__in=areas))
        unknown = set(areas) - {a.slug for a in area_objs}
        if unknown:
            valid = list(Area.objects.values_list("slug", flat=True))
            raise LeadUpdateRejected("UNKNOWN_AREA", f"Unknown areas {sorted(unknown)}. Valid: {valid}")
    for key, value in changes.items():
        setattr(lead, key, value)
    if declined:
        lead.declined_fields = sorted(set(lead.declined_fields) | set(declined))
    if changes or area_objs or declined:
        lead.facts_updated_at = timezone.now()
    lead.save()
    if areas is not None:
        lead.areas_wanted.set(area_objs)
    recompute_qualification(lead)
    return {"updated": sorted(changes) + (["areas_wanted"] if areas is not None else [])}


def still_missing(lead: Lead) -> list[str]:
    return missing_fields(lead_facts(lead))


def record_consent(phone: str, event_type: ConsentEventType, keyword: str, message: Any = None) -> None:
    lead = Lead.objects.filter(phone_number=phone).first()
    ConsentEvent.objects.create(phone_number=phone, lead=lead, event_type=event_type, keyword=keyword, message=message)
    if lead:
        lead.is_opted_out = event_type == ConsentEventType.OPT_OUT
        lead.save(update_fields=["is_opted_out", "updated_at"])


def set_do_not_message(lead: Lead, staff: Any, blocked: bool, reason: str = "") -> None:
    """Staff records that a lead must not be messaged (or may be again). Same effect as the lead texting STOP or START,
    kept in the consent history with who did it and why."""
    if lead.is_opted_out == blocked:
        return
    ConsentEvent.objects.create(
        phone_number=lead.phone_number,
        lead=lead,
        event_type=ConsentEventType.OPT_OUT if blocked else ConsentEventType.OPT_IN,
        keyword="STAFF",
        source="STAFF",
        recorded_by=staff if getattr(staff, "pk", None) else None,
        reason=reason.strip()[:200],
    )
    lead.is_opted_out = blocked
    lead.save(update_fields=["is_opted_out", "updated_at"])
    write_audit(
        staff,
        "UPDATE",
        "Lead",
        lead.pk,
        {"is_opted_out": [not blocked, blocked], "source": "STAFF", "reason": reason.strip()[:200]},
    )


def mark_asked(lead: Lead, fields: list[str]) -> None:
    counts = dict(lead.asked_counts)
    for f in fields:
        counts[f] = counts.get(f, 0) + 1
    lead.asked_counts = counts
    lead.save(update_fields=["asked_counts", "updated_at"])


# --- delete / forget ---------------------------------------------------------------------------


def lead_delete_impact(lead: Lead) -> dict[str, Any]:
    from apps.core import removal

    return removal.plan_lead(lead).payload()


def soft_delete_lead(lead: Lead, staff: Any = None, *, notify: bool = True) -> dict[str, Any]:
    """Hide the lead, cancel what they had booked and close their chats. Chats and messages are kept."""
    from apps.core import removal

    return removal.remove_lead(lead, staff, notify=notify)


@transaction.atomic
def forget_lead(lead: Lead, staff: Any = None) -> None:
    """Privacy erasure: anonymise personal data. Only a hashed phone survives, in ConsentEvent, so an
    opt-out still holds if the number ever writes in again."""
    import hashlib

    from apps.conversations.models import Message
    from apps.core import removal
    from apps.core.services import write_audit

    removal.wind_down_lead(lead, staff, notify=False, reason="lead erased")  # an erased person is not messaged
    digest = hashlib.sha256(lead.phone_number.encode()).hexdigest()[:20]
    ConsentEvent.objects.filter(phone_number=lead.phone_number).update(phone_number=f"sha256:{digest}", lead=None)
    Message.objects.filter(conversation__lead=lead).update(body="[erased]", payload=None)
    lead.name, lead.email, lead.crm_external_id, lead.phone_number = "", "", "", f"erased-{lead.pk}"
    lead.budget_min = lead.budget_max = lead.bedrooms_min = None
    lead.areas_wanted.clear()
    lead.mark_deleted()
    write_audit(staff, "DELETE", "Lead", lead.pk, {"erased": True})
