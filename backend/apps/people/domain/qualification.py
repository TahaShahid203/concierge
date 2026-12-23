"""Lead qualification. Pure functions: the model never sets the status, code does."""

from __future__ import annotations

from dataclasses import dataclass, field

from apps.people.domain.enums import Qualification

# Priority order in which missing fields are asked.
PRIORITY_FIELDS = ("budget_max", "bedrooms_min", "areas_wanted", "timeline")
UNQUALIFIED_BUDGET_RATIO = 0.8


@dataclass(frozen=True)
class LeadFacts:
    budget_max: int | None = None
    bedrooms_min: int | None = None
    areas_wanted: tuple[str, ...] = ()
    timeline: str = ""
    name: str = ""
    declined: frozenset[str] = field(default_factory=frozenset)


def known_fields(facts: LeadFacts) -> list[str]:
    known = []
    if facts.budget_max is not None:
        known.append("budget_max")
    if facts.bedrooms_min is not None:
        known.append("bedrooms_min")
    if facts.areas_wanted:
        known.append("areas_wanted")
    if facts.timeline:
        known.append("timeline")
    return known


def missing_fields(facts: LeadFacts) -> list[str]:
    """Fields still unknown and not declined, in asking order (name first, then the qualifying fields)."""
    known = set(known_fields(facts))
    missing = [f for f in PRIORITY_FIELDS if f not in known and f not in facts.declined]
    if not facts.name and "name" not in facts.declined:
        missing.insert(0, "name")  # a lead who wrote in cold: learn who they are first
    return missing


def compute_qualification(facts: LeadFacts, cheapest_listing_price: int | None) -> tuple[Qualification, str]:
    """QUALIFIED = budget + (bedrooms or areas) + timeline. UNQUALIFIED is an internal label."""
    if (
        facts.budget_max is not None
        and cheapest_listing_price is not None
        and facts.budget_max < cheapest_listing_price * UNQUALIFIED_BUDGET_RATIO
    ):
        return Qualification.UNQUALIFIED, "Budget is well below the cheapest available listing."
    known = set(known_fields(facts))
    if not known:
        return Qualification.NEW, ""
    if "budget_max" in known and ({"bedrooms_min", "areas_wanted"} & known) and "timeline" in known:
        return Qualification.QUALIFIED, ""
    return Qualification.QUALIFYING, ""
