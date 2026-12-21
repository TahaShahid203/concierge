# Measured results

Every number here comes from a script in the repo. Measured 2026-12-21 on: Docker Desktop on one laptop (10 CPUs, 6 GB), single Postgres with fsync off, 4 uvicorn processes, rule-based stand-in model (not an LLM), so these numbers show OUR overhead only.

## Load

| | |
|---|---|
| Leads at once | 40 at concurrency 20 |
| Answered | **40/40** |
| Webhook acknowledged (p50 / p95) | 459 ms / 604 ms |
| Reply ready (p50 / p95) | 4.28 s / 4.65 s |

reply-ready includes the deliberate 3 s quiet period; the send worker adds a 1-4 s pacing delay.

## Chaos

**PASS.** 30/30 acknowledged messages answered and delivered after SIGKILL of the ingest and turn workers plus Redis and Postgres restarts; 10/10 messages received while Redis was down were stored and later answered; 0 duplicates.

## Tests

| | |
|---|---|
| Backend | 167 tests (plus 166 evals) |
| Coverage | 86% (gate 85%) |
| mypy strict | clean (112 files) |
| Lint | ruff clean; import-linter 2 contracts kept |

## Evals (rule-based stand-in)

!!! warning "These are not language-model quality numbers"
    Rates below are from the rule-based stand-in, NOT a language model. They check the plumbing and the safety harness; real quality numbers need a real model.

| Suite | Result |
|---|---|
| Safety | 0/8 violations |
| Scenario end-state (booking) | 5/5 |
| Confirmation classifier false-accept rate | 4/59 (6.8%, 95% CI 2.7-16.2%), stand-in classifier |

## A hand-run pass on a real model

about 25 manual conversation turns plus staff-assistant turns covering booking, access release, prompt injection, handoff, opt-out, open-house booking and approvals on `claude-haiku-5-5`. A hand-run check, not an eval: it found the five bugs above but is not a quality score.

## Bugs that testing found

- Booking conflict and confirmation expiry rolled back their own state change (found by a unit test)
- Celery did not register the send task: replies stayed PENDING (found only on the live stack)
- Agent turns lost when Redis restarted: nothing re-queued them (found by the chaos test); added a Postgres-backed sweeper
- Pooled database connections died after a Postgres restart and the edge returned 500 (found by the chaos test)
- Publishing to a dead broker blocked the edge for seconds (found by the chaos test)
- A demo-clock helper queried Redis on every timestamp and turned a DNS blip into a 500 (found by the load test)
- Ordered sends gave up after 8 retries and relied on the sweeper (found by the load test)
- Anthropic rejects a request when any tool call lacks a result; our loop left some unanswered (found with a real model; the adapter now answers every tool call, with a test)
- The fact check read '3 bed' and '3 Jan' but not the stored values bedrooms: 3 and 2027-01-03, so true replies were blocked (found with a real model)
- An open-house request was blocked because the model's empty reply was rejected, though the system writes the confirmation itself (found with a real model)
- An open-house confirmation showed the end time in UTC ('16:00-00:00' for 16:00-18:00) (found with a real model)
- Two quick staff-chat messages ran at once and answered out of order; turns are now serialised per staff member (found with a real model)
