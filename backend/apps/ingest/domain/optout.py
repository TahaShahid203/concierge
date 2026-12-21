"""Opt-out keywords. Whole-message match only, so 'please stop by at 5' never unsubscribes."""

import re

from apps.people.domain.enums import ConsentEventType

# CANCEL / END / QUIT are deliberately absent: 'cancel my viewing' must not unsubscribe a lead.
OPT_OUT_KEYWORDS = frozenset({"stop", "stopall", "unsubscribe"})
OPT_IN_KEYWORDS = frozenset({"start", "unstop"})

_STRIP = re.compile(r"[^\w]+", re.UNICODE)


def classify_keyword(text: str) -> tuple[ConsentEventType, str] | None:
    word = _STRIP.sub("", text.strip().lower())
    if word in OPT_OUT_KEYWORDS:
        return ConsentEventType.OPT_OUT, word.upper()
    if word in OPT_IN_KEYWORDS:
        return ConsentEventType.OPT_IN, word.upper()
    return None
