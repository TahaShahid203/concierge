# 0004. Postgres remembers, Redis only delivers

Status: accepted

## Context
Queues lose jobs when they crash or restart.

## Decision
Every webhook receipt is stored before anything is queued. Sweepers re-queue stale receipts, unprocessed events and unanswered messages from Postgres. The chaos test kills workers and restarts Redis and Postgres and asserts nothing is lost.

## Rejected
Trusting Celery/Redis delivery guarantees.

## Trade-off
Some duplicate work, made harmless by idempotency.
