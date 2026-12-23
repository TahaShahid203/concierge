# 0009. Live updates over WebSockets, published after commit

Status: accepted

## Context
An inbox needs push, and a client must never see an event for data that rolled back.

## Decision
Django Channels with a Redis layer; events are small notifications published with `transaction.on_commit`. The client reconnects with backoff, refetches after reconnecting and falls back to polling.

## Rejected
Polling.

## Trade-off
Proxies need WebSocket upgrade headers.
