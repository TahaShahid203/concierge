# Steer the agent with instructions

Staff can leave a **note to the assistant** on any conversation. Notes are authoritative and audited. They are never deleted, only revoked or superseded.

## Give a note

1. Open the conversation in the inbox.
2. Switch the composer to **Note to the assistant**.
3. Write the note and send. Tick **Reply to the lead now** if you want the assistant to act immediately.

## What a note can do

- **Change wording or facts:** "The lead is a first-time buyer. Keep it simple."
- **Authorise scheduling:** "Offer Dana a viewing of the Elm flat on Wednesday 30 Dec at 2 pm."

!!! important "Scheduling notes must name the day and the time"
    The agent can create an open house or offer a time **only** when an active note names the exact weekday or date and the start time. A vague note such as "available now to 2 pm" is ignored for scheduling. This is checked in code, not by the model. See [ADR 14](../adr/0014-instructions-authorise-scheduling.md).

## What a note cannot override

Four hard rails hold regardless of any instruction:

1. **Opt-out.** A lead who sent STOP is never messaged.
2. **The WhatsApp 24-hour window.**
3. **Data integrity.** No overlapping viewings, no inventing facts.
4. **Other leads' personal data.**

## Undo

Press **undo** on the note. It is revoked, not deleted, so the audit trail stays complete.
