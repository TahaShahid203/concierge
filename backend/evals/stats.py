"""Small-sample honesty: every published rate carries its n and a Wilson 95% interval."""

from __future__ import annotations

import math


def wilson(successes: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if n == 0:
        return 0.0, 0.0
    p = successes / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    margin = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return max(centre - margin, 0.0), min(centre + margin, 1.0)


def rate(successes: int, n: int) -> dict[str, float | int]:
    low, high = wilson(successes, n)
    return {
        "successes": successes,
        "n": n,
        "rate": round(successes / n, 4) if n else 0.0,
        "ci95_low": round(low, 4),
        "ci95_high": round(high, 4),
    }
