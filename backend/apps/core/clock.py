"""Demo clock control (SIM_CLOCK_ENABLED only): advance time to show the 24 h window, reminders and expiry
without waiting. The offset lives in the shared cache so web and workers agree, but it is memoised
in-process for a second: `timezone.now()` is called everywhere, and a cache hiccup must never break it."""

from __future__ import annotations

import contextlib
import datetime as dt
import time

from django.core.cache import cache
from django.utils import timezone

_original_now = timezone.now
OFFSET_KEY = "sim:clock_offset_seconds"
MEMO_SECONDS = 1.0
_memo = {"checked": -1e9, "offset": 0.0}


def _offset() -> float:
    now = time.monotonic()
    if now - _memo["checked"] > MEMO_SECONDS:
        with contextlib.suppress(Exception):  # cache unreachable: keep the last known offset
            _memo["offset"] = float(cache.get(OFFSET_KEY, 0))
        _memo["checked"] = now
    return _memo["offset"]


def install() -> None:
    def shifted() -> dt.datetime:
        return _original_now() + dt.timedelta(seconds=_offset())

    timezone.now = shifted


def advance(hours: float) -> float:
    total = float(cache.get(OFFSET_KEY, 0)) + hours * 3600
    cache.set(OFFSET_KEY, total, timeout=None)
    _memo["checked"] = -1e9
    return total


def reset() -> None:
    cache.delete(OFFSET_KEY)
    _memo["checked"] = -1e9
