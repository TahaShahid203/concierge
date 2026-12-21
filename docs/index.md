---
title: Concierge documentation
hide:
  - navigation
  - toc
---

# Concierge

**An AI assistant that answers a real-estate agency's WhatsApp leads, arranges viewings through the human team, and knows when to step aside.**

Concierge is a portfolio project on **simulated data**: a fictional agency ("Maple & Co"), fake listings, and a built-in WhatsApp simulator. It is built to show how to make an AI agent *trustworthy*: it can search listings and answer questions, but it cannot invent facts, cannot book on its own, and hands over to a person with a specific reason.

![The staff inbox](img/inbox.png)

<div class="grid cards" markdown>

-   :material-rocket-launch: **Run it in 10 minutes**

    Start the whole stack with Docker and follow one lead from first message to confirmed booking.

    [:octicons-arrow-right-24: Quickstart](tutorials/quickstart.md)

-   :material-lightbulb-on: **Understand how it works**

    The architecture, the life of a message, and why the model is kept on a short leash.

    [:octicons-arrow-right-24: Architecture](concepts/architecture.md)

-   :material-wrench: **Get something done**

    Use a real model, give the agent an instruction, run the quality gates, add a tool.

    [:octicons-arrow-right-24: How-to guides](guides/real-model.md)

-   :material-book-open-variant: **Look something up**

    Every tool, endpoint, table, setting and measured number, generated from the code.

    [:octicons-arrow-right-24: Reference](reference/tools.md)

</div>

## What makes it different

- **The model cannot book.** Bookings come from a state machine, after a classifier-checked "yes". [Why](adr/0002-the-model-cannot-book.md)
- **Facts come from SQL, not from the model's memory.** Every price, time and date in a reply must appear in that turn's tool results. [Why](adr/0001-structured-sql-for-listing-facts.md)
- **Compound messages are handled completely.** "When can I visit, and how do I get in?" must do both, enforced in code. [Why](adr/0005-declare-intents-then-verify.md)
- **Nothing is lost.** Postgres remembers, Redis only delivers, and a chaos test kills workers to prove it. [Why](adr/0004-postgres-is-the-source-of-truth.md)
- **Staff stay in control.** A live inbox, instructions that steer the agent, and an assistant that proposes while a human approves. [Why](adr/0013-staff-assistant-proposes-humans-approve.md)

## By the numbers

| | |
|---|---|
| Backend tests | **167**, 86% coverage, `mypy --strict` clean |
| Chaos test | **30/30** messages answered after workers were killed and Redis and Postgres restarted |
| Load | **40/40** leads answered, webhook acknowledged in a median of 459 ms |

See [Measured results](reference/measured.md) for what these numbers do and do not show.

!!! warning "Read the limits"
    Simulated data and channel. No live SMS, no real WhatsApp, no real clients, and no real-model quality scores yet. [Honest limits](project/limits.md)
