# Reliability

A lead's message must never vanish. The design assumes processes die and services restart.

## Postgres remembers, Redis delivers

Every inbound message is stored in Postgres before the edge says OK. Redis only moves work around. If Redis is lost, nothing permanent is lost: sweepers read Postgres, find unanswered messages and unfinished runs, and queue them again. [ADR 4](../adr/0004-postgres-is-the-source-of-truth.md)

## Leases and sweepers

- **Per-conversation lease.** One agent per chat, renewed by a heartbeat. If a worker dies, the lease lapses.
- **Sweepers.** Find runs that lost their worker, unhandled messages, overdue handoffs, expiring requests and unsent replies.

## At-least-once sending

A lost reply is worse than a rare duplicate, so sends are retried until acknowledged. [ADR 12](../adr/0012-at-least-once-sending.md)

## Provider failure

Model calls retry with backoff, then trip a circuit breaker. After repeated failure a specific handoff is created and the lead gets a holding message.

## Proven by breaking it

The chaos test kills the ingest and turn workers with `SIGKILL`, restarts Redis and Postgres, and counts what is lost.

| Result | |
|---|---|
| Acknowledged messages answered | **30 / 30** |
| Received while Redis was down, later answered | **10 / 10** |
| Lost or duplicated | **0** |

See [Measured results](../reference/measured.md), which also lists the bugs that testing found and how they were fixed.

## Known edge

A webhook arriving while Postgres is down can be lost unless the sender retries. See [Honest limits](../project/limits.md).
