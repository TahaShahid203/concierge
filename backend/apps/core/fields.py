"""Helpers that turn plain Python enums into text columns guarded by CHECK constraints.

Enums are stored as text (not native Postgres ENUM types) because changing a CHECK
constraint is a plain migration, while changing a native enum is awkward.
"""

from enum import StrEnum
from typing import Any

from django.contrib.postgres.fields import ArrayField
from django.db import models


def enum_choices(enum: type[StrEnum]) -> list[tuple[str, str]]:
    return [(member.value, member.name.replace("_", " ").title()) for member in enum]


def enum_field(enum: type[StrEnum], **kwargs: Any) -> Any:
    kwargs.setdefault("max_length", 40)
    return models.CharField(choices=enum_choices(enum), **kwargs)


def enum_array_field(enum: type[StrEnum], **kwargs: Any) -> Any:
    kwargs.setdefault("default", list)
    return ArrayField(models.CharField(max_length=40, choices=enum_choices(enum)), **kwargs)


def enum_check(
    name: str, field: str, enum: type[StrEnum], *, nullable: bool = False, array: bool = False
) -> models.CheckConstraint:
    values = [member.value for member in enum]
    condition = models.Q(**{f"{field}__contained_by": values}) if array else models.Q(**{f"{field}__in": values})
    if nullable:
        condition |= models.Q(**{f"{field}__isnull": True})
    return models.CheckConstraint(condition=condition, name=name)
