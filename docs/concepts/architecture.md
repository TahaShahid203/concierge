# Architecture

Concierge is a Django backend with Celery workers, a React staff UI, and Postgres as the source of truth.

![How a message travels through the system](../img/flow.svg)

## The pieces

| Component | Role |
|---|---|
| **Edge** (Django, ASGI) | Receives signed webhooks, stores a receipt, replies OK fast. It never calls a model. |
| **Postgres + pgvector** | Source of truth for everything: messages, viewings, runs. Also stores embeddings for prose search. |
| **Redis** | Delivers jobs and live events only. Losing it costs nothing permanent. |
| **Workers** (Celery) | Four queues: ingest, turns, send and maintenance. Plus a scheduler. |
| **Agent harness** | Runs one conversation turn: model, validated tools, verification, commit. |
| **Staff UI** (React) | Live inbox over WebSockets, viewings, listings, assistant, health. |
| **Simulator** | A built-in WhatsApp stand-in, so the whole thing runs without Twilio. |

## Principles

1. **The model proposes. Code decides.** Every consequential step has a check that does not rely on the model behaving.
2. **Facts come from tools.** Listing facts live in SQL; retrieval over embeddings is used only for prose (policies, area guides). [ADR 1](../adr/0001-structured-sql-for-listing-facts.md)
3. **Postgres remembers, Redis delivers.** Every receipt is stored before we acknowledge, and sweepers re-queue anything that fell through. [ADR 4](../adr/0004-postgres-is-the-source-of-truth.md)
4. **Writes go through services.** The React app does all CRUD, but only via a service layer that enforces state machines and writes audit entries, never the Django admin. [ADR 8](../adr/0008-react-only-crud-and-service-layer.md)
5. **Humans hold the calendar.** Viewing times come from staff; the model relays them. [ADR 2](../adr/0002-the-model-cannot-book.md)

## Layers

Code is organised in layers and enforced with import-linter: domain rules have no framework imports, services depend on models, and views depend on services. A violation fails CI.

## Related

- [Life of a message](message-lifecycle.md)
- [The agent harness](agent-harness.md)
- [Reliability](reliability.md)
- [Data model](../reference/data-model.md)
