# Life of a message

What happens between a lead pressing send and a reply arriving. This is the path the [animated diagram](architecture.md) shows.

## 1. The edge

A signed webhook arrives. We verify the signature, store an `InboundEvent` receipt in Postgres, and only then answer `200 OK`. A replayed message is ignored because the provider's message id is unique.

## 2. The gate

Cheap checks run in code before any model sees the message:

- **Opt-out.** Whole-message `STOP`, `STOPALL` or `UNSUBSCRIBE` unsubscribes the lead. `CANCEL` does not, because a lead cancelling a viewing must not be unsubscribed. [ADR 11](../adr/0011-opt-out-keywords.md)
- **A human owns the chat.** The assistant stays silent and staff are notified.
- **Unsupported media** gets one fixed reply.
- **Floods** are rate limited.

## 3. The queue

A short quiet period (3 seconds) turns a burst of messages into one turn. A per-conversation lease ensures only one agent works on a chat at a time.

## 4. The agent turn

The model [declares its intents](agent-harness.md#declare-intents-first), uses validated tools, and writes a structured final answer. If a new message lands mid-turn, the draft is discarded and the turn restarts with everything.

## 5. Verification

Code checks the draft: every price, time and date came from a tool result, every declared intent was resolved, no secret leaked, no fake booking. If it fails twice, a specific handoff is created for staff. [Details](agent-harness.md#verify-in-code)

## 6. Commit

In one transaction: the reply is stored, the lead's facts are updated, intents are recorded, and state changes are saved. Live events are published **after** the commit, so a client never sees an event for data that rolled back.

## 7. Send

Replies are sent in order with natural pacing. At send time we re-check opt-out and the 24-hour WhatsApp window. Sending is **at-least-once**: after a crash a lead may rarely get the same reply twice, but never none. [ADR 12](../adr/0012-at-least-once-sending.md)

!!! tip "See it for yourself"
    Open any assistant message in the staff inbox and press **Why?** to see the tools it called and the verification result.
