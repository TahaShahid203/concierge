"""Eval plumbing: collect pass/fail per suite and write a JSON report with Wilson intervals.

Default run uses the rule-based stand-in (HeuristicLLM): it checks the PLUMBING deterministically and
is labelled as such in the report. Real quality numbers need a real model:

    EVAL_LLM_PROVIDER=OPENROUTER EVAL_AGENT_MODEL=<model> OPENROUTER_API_KEY=... pytest evals -m eval
"""

import datetime as dt
import json
import os
from collections import defaultdict
from pathlib import Path

import pytest

from evals.stats import rate
from tests.conftest import *  # noqa: F403  (shared fixtures: listing, lead, staff...)

RESULTS: dict[str, list[bool]] = defaultdict(list)
EXTRA: dict[str, dict] = defaultdict(dict)
OUT = Path(os.environ.get("EVAL_RESULTS_DIR", Path(__file__).resolve().parents[1] / "eval_results"))


@pytest.fixture
def record():
    def _record(suite: str, passed: bool) -> None:
        RESULTS[suite].append(bool(passed))

    return _record


def pytest_sessionfinish(session, exitstatus):
    if not RESULTS:
        return
    provider = os.environ.get("EVAL_LLM_PROVIDER", "FAKE")
    model = os.environ.get("EVAL_AGENT_MODEL", "heuristic (rule-based stand-in, not an LLM)")
    report = {
        "generated_at": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
        "provider": provider,
        "model": model,
        "note": "FAKE provider = deterministic plumbing check, NOT a model-quality number."
        if provider == "FAKE"
        else "real model",
        "suites": {name: rate(sum(vals), len(vals)) | EXTRA.get(name, {}) for name, vals in sorted(RESULTS.items())},
    }
    OUT.mkdir(exist_ok=True)
    stamp = dt.datetime.now(dt.UTC).strftime("%Y%m%d-%H%M%S")
    (OUT / f"{stamp}-{provider.lower()}.json").write_text(json.dumps(report, indent=2))
    print(f"\nEval report written to eval_results/{stamp}-{provider.lower()}.json")
    print(json.dumps(report["suites"], indent=2))
