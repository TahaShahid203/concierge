from typing import Any

from apps.core.models import AuditEntry


def write_audit(staff: Any, action: str, model: str, object_id: Any, changes: dict[str, Any] | None = None) -> None:
    """Record who did what. Called by services for every UI create/update/delete."""
    AuditEntry.objects.create(
        staff=staff if getattr(staff, "pk", None) else None,
        action=action,
        model=model,
        object_id=str(object_id),
        changes=changes or {},
    )
