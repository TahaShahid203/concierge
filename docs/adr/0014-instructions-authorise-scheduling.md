# 0014 A staff instruction can authorise the lead-facing agent to schedule

**Status:** accepted · **Date:** 2026-12-21

## Context
A note such as "offer Dana Wednesday at 2 pm" should be able to make the lead-facing assistant act, not only change its wording. Earlier the model had no way to create a viewing slot (ADR 2), so notes could never save anything.

## Decision
Two tools, `create_open_house` and `offer_viewing_time`, exist **only while a staff instruction is active** on the conversation, and each call must be backed by an instruction that names the exact weekday (or date) and the start time (`instruction_auth.instruction_supports`). A vague note ("available now to 2 pm") is refused. The instruction's author becomes the host or offerer, calls are idempotent, overlaps are stopped by the Postgres exclusion constraints, and the audit log records that the agent acted on that person's instruction. The model still cannot book: leads confirm through the normal state machine.

## Rejected
- *Let any lead message trigger scheduling:* the tools do not exist unless staff wrote an instruction.
- *Trust the model to read the note correctly:* the code checks that the note literally contains the day and time.

## Trade-off
Staff must be specific. A vague note leaves the lead-facing agent saying the team will confirm, which is the safe failure.
