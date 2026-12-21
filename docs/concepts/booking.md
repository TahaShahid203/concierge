# Booking and consent

The model cannot book a viewing. A booking is created only by a state machine, after a verified "yes". [ADR 2](../adr/0002-the-model-cannot-book.md)

![The viewing request state machine](../img/states.svg)

## The flow

1. **Request.** The lead asks for a viewing. The agent calls `request_viewing`, which creates a request waiting for staff (`AWAITING_STAFF`). The lead's name is required.
2. **Offer.** A staff member offers one to three times. The lead is messaged by the system (`OFFERS_SENT`).
3. **Choose.** The lead picks a time. The system writes a confirmation: *"Please confirm: view ... on Wed 23 Dec, 14:00. Reply YES to confirm."* (`AWAITING_LEAD_CONFIRM`)
4. **Consent.** The lead replies. A narrow classifier decides.
5. **Book.** Only on a clear yes does code create the booking (`CONFIRMED`) and write "You're booked".

Requests also expire: a confirmation after 24 hours, an offers-sent request after 72 hours, with one reminder.

## Why a classifier, not a phrase list

People say yes in countless ways. A strict list rejects real agreement; a loose one accepts "yes, but...". The classifier sees only the confirmation and the reply, answers `ACCEPTS`, `DOES_NOT_ACCEPT` or `UNCERTAIN`, and must quote the exact words, which code verifies appear in the message. Uncertain is never a yes. [ADR 3](../adr/0003-narrow-confirmation-classifier.md)

| Lead says | Result |
|---|---|
| "yes" / "sounds good" | Books |
| "yes but can we do 11:30?" | Does not book; asks to confirm or choose another time |
| "maybe" | Does not book |

The classifier has its own measured false-accept rate. See [Measured results](../reference/measured.md).

## The database has the last word

Postgres exclusion constraints make overlapping private viewings at one listing, or for one host, impossible even when two leads race. Open houses have a capacity enforced under a row lock.

## Open houses

Open houses are created by staff (or by the agent when a specific staff note authorises it; see [Steer the agent](../guides/staff-instructions.md)). A lead signs up with `request_viewing`, then confirms the same way.
