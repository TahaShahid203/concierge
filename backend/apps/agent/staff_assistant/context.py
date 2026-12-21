from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field
from typing import Any


@dataclass
class StaffToolContext:
    """What staff tools may touch. The staff member is the authenticated user, never model-supplied."""

    staff: Any
    now: dt.datetime
    timezone: str
    declared: list[Any] = field(default_factory=list)  # unused: the staff assistant has no intent protocol
    ok_calls: list[tuple[str, dict[str, Any]]] = field(default_factory=list)
    result_texts: list[str] = field(default_factory=list)
    proposed: list[Any] = field(default_factory=list)
