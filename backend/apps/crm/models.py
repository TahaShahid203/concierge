from django.db import models

from apps.core.fields import enum_check, enum_field
from apps.crm.domain.enums import CRMAdapterName, CRMStatus


class CRMSyncLog(models.Model):
    lead = models.ForeignKey("people.Lead", on_delete=models.CASCADE, related_name="crm_syncs")
    adapter = enum_field(CRMAdapterName)
    operation = models.CharField(max_length=40)
    request = models.JSONField(default=dict)
    response = models.JSONField(default=dict)
    status = enum_field(CRMStatus, default=CRMStatus.PENDING)
    attempts = models.PositiveSmallIntegerField(default=0)
    last_error = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            enum_check("crm_adapter_valid", "adapter", CRMAdapterName),
            enum_check("crm_status_valid", "status", CRMStatus),
        ]
