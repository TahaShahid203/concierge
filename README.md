# Concierge

An AI assistant that answers a real-estate agency's **WhatsApp** leads, arranges viewings **through the human team**, and knows when to hand off. A portfolio project on **simulated data**: a fictional agency ("Maple & Co"), fake listings, a built-in WhatsApp simulator.

![Staff inbox](docs/img/inbox.png)

![Message flow](docs/img/flow.svg)

> **Documentation:** start at [`docs/index.md`](docs/index.md): a quickstart, how-to guides, the concepts behind the design, generated reference, and the decision records. Preview it as a site with `make docs-serve`.

## What makes it different
- **The model cannot book.** Viewings are negotiated through staff; a state machine creates the booking only after a classifier-checked "yes". ([ADR 2](docs/adr/0002-the-model-cannot-book.md), [ADR 3](docs/adr/0003-narrow-confirmation-classifier.md))
- **Compound messages are handled completely.** "When can I visit and how do I get in?" must log the viewing request *and* answer, enforced in code. ([ADR 5](docs/adr/0005-declare-intents-then-verify.md))
- **Facts come from SQL, not embeddings.** Every price, time and date in a reply must appear in that turn's tool results. ([ADR 1](docs/adr/0001-structured-sql-for-listing-facts.md))
- **Nothing is lost.** Postgres remembers, Redis only delivers; a chaos test kills workers and restarts Redis/Postgres. ([ADR 4](docs/adr/0004-postgres-is-the-source-of-truth.md))
- **Staff stay in control:** live inbox over WebSockets, `@agent` instructions, takeover and hand-back, full audit.
- **A staff assistant that proposes, you approve.** Ask in plain words ("what needs me?", "create an open house Wednesday at 4 pm"); every change appears as a card and nothing happens until you press Approve. The card text is written by code, and lead text reaches the assistant as data. ([ADR 13](docs/adr/0013-staff-assistant-proposes-humans-approve.md))
- **Notes can authorise scheduling, only when specific.** A staff note naming an exact day and time ("Offer Dana Wednesday 30 Dec at 2 pm") lets the lead-facing agent create that slot; a vague note is refused. ([ADR 14](docs/adr/0014-instructions-authorise-scheduling.md))

![Staff assistant](docs/img/assistant.png)

![Data model](docs/img/erd.svg)

## Run it
```bash
cp .env.example .env
make up                         # Postgres, Redis, web, 4 workers, beat, frontend, demo data
open http://localhost:5173      # staff inbox: sara@maple.test / demo1234
open http://localhost:5173/demo # the lead's phone and the staff screen side by side
make smoke                      # a full lead -> bot -> staff -> booking journey over real HTTP
```
By default a **rule-based stand-in** plays the model (`LLM_PROVIDER=FAKE`), so everything runs without an API key. To use a real model set `LLM_PROVIDER=ANTHROPIC` with `ANTHROPIC_API_KEY` (tested with `claude-haiku-5-5`) or `LLM_PROVIDER=OPENROUTER` with `OPENROUTER_API_KEY`, plus `AGENT_MODEL`/`CLASSIFIER_MODEL`/`SUMMARY_MODEL` in `.env`. Free OpenRouter models work for the lead flow but are slow, rate-limited and call tools unreliably.
Reset to clean demo data any time with `docker compose exec web python manage.py reset_demo --yes` (it keeps listings, documents and staff logins).

## Quality gates
`make lint typecheck test evals` · ruff, `mypy --strict`, import-linter layer rules, 167 tests with an 85% coverage gate (86% measured) on real Postgres, every DB constraint has a test that tries to violate it, deterministic evals with a regression gate. CI: [`.github/workflows/ci.yml`](.github/workflows/ci.yml).

## Measured (one laptop, rule-based stand-in model, so this is our overhead only)
| | |
|---|---|
| Edge acknowledges a webhook, 20 leads at once | p50 459 ms, p95 604 ms |
| Reply ready (incl. a deliberate 3 s quiet period) | p50 4.28 s, p95 4.65 s, 40/40 answered |
| Chaos: SIGKILL workers + restart Redis and Postgres | 30/30 acknowledged messages answered; 10/10 received during a Redis outage answered; 0 lost |
| Eval safety suite (stand-in) | 0 violations in 8 cases |

A hand-run pass on Claude Haiku (about 25 conversation turns covering booking, access release, prompt injection, handoff, opt-out, open houses and staff approvals) found five real bugs, all fixed with regression tests ([`docs/measured.json`](docs/measured.json)). That is a check, not a quality score.

Real language-model quality numbers are **not** published here: they need a real model run (`make evals` with `EVAL_LLM_PROVIDER=OPENROUTER`). The eval reports state which model produced them.

## Honest limits
Simulated data and channel. No live SMS, no A2P registration, no production WhatsApp, no real clients. The real WhatsApp Flow adapter and Twilio's quoted-reply field were not run live. Sending is at-least-once (a rare duplicate is possible). A webhook arriving while Postgres is down can be lost unless the sender retries. A model that never declares an intent is invisible to the intent check. The staff assistant can quote old chat history and does not yet see which of its proposals were already approved. For-sale listings only, one currency. No Playwright end-to-end suite yet (the Python live smoke, chaos and load scripts cover the journey). Dev Postgres runs with fsync off for speed; never do that in production.

## Layout
`backend/apps/{ingest,agent,conversations,viewings,catalog,people,crm,realtime,api,core}` · `frontend/` (React + TypeScript) · `evals/` (in `backend/evals`) · `scripts/` (smoke, load, chaos, eval gate) · `docs/` (site, ADRs, generated diagrams).
