"""Circuit breaker shared across workers (Django cache = Redis in production)."""

from __future__ import annotations

import time

from django.conf import settings
from django.core.cache import cache

FAILURES = "llm:failures"
OPEN_UNTIL = "llm:open_until"
OPENED_AT = "llm:opened_at"


def is_open() -> bool:
    until = cache.get(OPEN_UNTIL)
    return bool(until and until > time.time())


def open_for_how_long() -> float:
    opened = cache.get(OPENED_AT)
    return time.time() - opened if opened else 0.0


def record_failure() -> None:
    cfg = settings.AGENT
    count = cache.get(FAILURES, 0) + 1
    cache.set(FAILURES, count, timeout=300)
    if count >= cfg["CIRCUIT_FAILURE_THRESHOLD"]:
        cache.set(OPEN_UNTIL, time.time() + cfg["CIRCUIT_OPEN_SECONDS"], timeout=cfg["CIRCUIT_OPEN_SECONDS"] * 10)
        if not cache.get(OPENED_AT):
            cache.set(OPENED_AT, time.time(), timeout=3600)
        cache.set(FAILURES, 0, timeout=300)


def record_success() -> None:
    cache.delete_many([FAILURES, OPEN_UNTIL, OPENED_AT])
