from typing import Any

import structlog
from celery import shared_task

from apps.crm.adapters import get_adapter
from apps.crm.domain.enums import CRMStatus
from apps.crm.models import CRMSyncLog
from apps.people.models import Lead

log = structlog.get_logger()
MAX_ATTEMPTS = 5


@shared_task(bind=True, name="apps.crm.tasks.sync_lead")
def sync_lead(self: Any, lead_id: int) -> None:
    """Push lead facts to the CRM in the background. Never blocks a reply; retries with backoff."""
    lead = Lead.all_objects.get(pk=lead_id)
    adapter = get_adapter()
    payload = adapter.build_payload(lead)
    entry = CRMSyncLog.objects.create(lead=lead, adapter=adapter.name, operation="upsert_contact", request=payload)
    entry.attempts += 1
    try:
        response = adapter.upsert_contact(payload)
    except Exception as exc:
        entry.last_error, entry.status = repr(exc)[:500], CRMStatus.PENDING
        entry.save()
        if self.request.retries >= MAX_ATTEMPTS - 1:
            entry.status = CRMStatus.FAILED
            entry.save()
            return
        raise self.retry(countdown=min(2**self.request.retries * 10, 600), exc=exc) from exc
    entry.response, entry.status = response, CRMStatus.OK
    entry.save()
    if response.get("id") and lead.crm_external_id != response["id"]:
        lead.crm_external_id = response["id"]
        lead.save(update_fields=["crm_external_id", "updated_at"])
