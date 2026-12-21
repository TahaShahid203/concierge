"""CRM adapters behind one interface. MockCRM is the default; GHLAdapter has the real API's shape
but has not been run against a live account (the README says so)."""

from __future__ import annotations

from typing import Any, Protocol

import httpx

from apps.crm.domain.enums import CRMAdapterName
from apps.people.models import Lead


class CRMAdapter(Protocol):
    name: CRMAdapterName

    def build_payload(self, lead: Lead) -> dict[str, Any]: ...
    def upsert_contact(self, payload: dict[str, Any]) -> dict[str, Any]: ...


def _payload(lead: Lead) -> dict[str, Any]:
    return {
        "phone": lead.phone_number,
        "name": lead.name,
        "email": lead.email,
        "budget_max": lead.budget_max // 100 if lead.budget_max else None,
        "bedrooms_min": lead.bedrooms_min,
        "timeline": lead.timeline,
        "qualification": lead.qualification,
        "areas": list(lead.areas_wanted.values_list("slug", flat=True)),
    }


class MockCRM:
    name = CRMAdapterName.MOCK

    def build_payload(self, lead: Lead) -> dict[str, Any]:
        return _payload(lead)

    def upsert_contact(self, payload: dict[str, Any]) -> dict[str, Any]:
        return {"id": f"mock-{abs(hash(payload['phone'])) % 10**8}", "created": True}


class GHLAdapter:
    """GoHighLevel-shaped: POST /contacts/upsert with customFields. Untested against a live account."""

    name = CRMAdapterName.GHL

    def __init__(self, token: str, location_id: str, client: httpx.Client | None = None) -> None:
        self._token, self._location, self._http = token, location_id, client or httpx.Client(timeout=15)

    def build_payload(self, lead: Lead) -> dict[str, Any]:
        facts = _payload(lead)
        return {
            "locationId": self._location,
            "phone": facts["phone"],
            "name": facts["name"],
            "email": facts["email"],
            "tags": [f"qualification:{facts['qualification'].lower()}"],
            "customFields": [
                {"key": k, "field_value": v} for k, v in facts.items() if k not in {"phone", "name", "email"}
            ],
        }

    def upsert_contact(self, payload: dict[str, Any]) -> dict[str, Any]:
        response = self._http.post(
            "https://services.leadconnectorhq.com/contacts/upsert",
            json=payload,
            headers={"Authorization": f"Bearer {self._token}", "Version": "2021-07-28"},
        )
        response.raise_for_status()
        return {"id": response.json().get("contact", {}).get("id", "")}


def get_adapter() -> CRMAdapter:
    return MockCRM()
