"""Does a staff instruction actually name the day and time the model wants to schedule?

Pure and strict on purpose: the tools that create viewings only run when an active instruction supports
the exact slot, so a vague or unrelated note cannot be stretched into a booking."""

from __future__ import annotations

import datetime as dt

from apps.agent.domain.verify import extract_facts

WEEKDAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")


def instruction_supports(text: str, start_local: dt.datetime) -> bool:
    facts = extract_facts(text)
    hhmm = f"{start_local.hour:02d}:{start_local.minute:02d}"
    time_ok = ("time", hhmm) in facts
    lowered = text.lower()
    weekday = WEEKDAYS[start_local.weekday()]
    day_ok = weekday in lowered or weekday[:3] in lowered.replace(".", " ").split()
    date_ok = ("date", f"{start_local:%b}".lower() + f"-{start_local.day}") in facts
    return time_ok and (day_ok or date_ok)
