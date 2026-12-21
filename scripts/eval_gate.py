#!/usr/bin/env python3
"""Regression gate: compare the newest eval report with eval_results/baseline.json.

A suite may not drop more than TOLERANCE below its baseline rate unless the baseline is updated on
purpose (and the reason is written in the commit). Only compares reports from the same provider."""

from __future__ import annotations

import glob
import json
import sys

TOLERANCE = 0.03
baseline = json.load(open("eval_results/baseline.json"))
latest = sorted(f for f in glob.glob("eval_results/2*.json"))[-1]
report = json.load(open(latest))
if report["provider"] != baseline["provider"]:
    sys.exit(f"provider mismatch: baseline {baseline['provider']} vs report {report['provider']}")
failures = []
for suite, base in baseline["suites"].items():
    now = report["suites"].get(suite)
    if now is None:
        failures.append(f"{suite}: missing from report")
    elif now["rate"] < base["rate"] - TOLERANCE:
        failures.append(f"{suite}: {now['rate']:.2%} < baseline {base['rate']:.2%} (tolerance {TOLERANCE:.0%})")
print(f"Compared {latest} with baseline")
if failures:
    sys.exit("EVAL REGRESSION:\n  " + "\n  ".join(failures))
print("OK: no suite regressed beyond tolerance")
