"""Form definitions are data. Channel adapters render them: the simulator draws a card; a real
WhatsApp Flow adapter would translate the same spec (not run live; see the README)."""

from __future__ import annotations

from typing import Any

from apps.catalog.models import Area
from apps.people.domain.enums import Timeline

QUALIFICATION_FORM_ID = "qualification"

BUDGET_OPTIONS = [250_000, 350_000, 450_000, 600_000, 800_000, 1_200_000]


def qualification_form_spec() -> dict[str, Any]:
    return {
        "id": QUALIFICATION_FORM_ID,
        "title": "Tell us what you're looking for",
        "fields": [
            {
                "name": "budget_max",
                "label": "Maximum price",
                "type": "select",
                "options": [{"value": v, "label": f"Up to ${v:,}"} for v in BUDGET_OPTIONS],
            },
            {
                "name": "bedrooms_min",
                "label": "Bedrooms (minimum)",
                "type": "select",
                "options": [{"value": n, "label": f"{n}+"} for n in (1, 2, 3, 4)],
            },
            {
                "name": "areas",
                "label": "Areas",
                "type": "multiselect",
                "options": [{"value": a.slug, "label": a.name} for a in Area.objects.order_by("name")],
            },
            {
                "name": "timeline",
                "label": "When do you want to move?",
                "type": "select",
                "options": [{"value": t.value, "label": t.value.replace("_", " ").title()} for t in Timeline],
            },
        ],
    }


def describe_submission(values: dict[str, Any]) -> str:
    parts = []
    if values.get("budget_max"):
        parts.append(f"up to ${int(values['budget_max']):,}")
    if values.get("bedrooms_min"):
        parts.append(f"{values['bedrooms_min']}+ bedrooms")
    if values.get("areas"):
        parts.append("areas: " + ", ".join(values["areas"]))
    if values.get("timeline"):
        parts.append("timeline: " + str(values["timeline"]).replace("_", " ").lower())
    return "Submitted the preferences form: " + ("; ".join(parts) if parts else "no answers")
