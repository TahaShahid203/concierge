# Removing things

Staff can delete a listing, a lead or a teammate and cancel a viewing. Each affects other records and sometimes real people, so the rules are fixed in code (`apps/core/removal.py`), shown before you confirm, and audited afterwards.

## Principles

1. **What a lead wrote is never deleted.** Chats and messages stay, always.
2. **Records are hidden, not erased** (soft delete), so history and audit trails still resolve. The only exception is a lead's privacy erasure, which anonymises their data instead.
3. **Derived data that would mislead is deleted.** A removed listing's search chunks go, so the assistant cannot quote it.
4. **Nothing is left holding a slot for something that no longer exists.** Requests and viewings are cancelled.
5. **People who were counting on it are told**, unless staff untick that or the person opted out. The text is fixed by code, never written by the model, and shown in the dialog before you confirm.
6. **Every effect is audited**, one entry per record changed, plus a summary on the record you removed.

## What each removal does

| | Hidden | Deleted | Cancelled | Kept | Told |
|---|---|---|---|---|---|
| **Listing** | the listing | its search chunks; secret-code grants for it | open requests, bookings and upcoming viewings or open houses; stale assistant proposals | every chat and message; past viewings | leads with a booking, a request, or an *interested* shortlist entry (see below) |
| **Lead** | the lead | nothing | their open requests and upcoming bookings (frees the slot); stale proposals | **the chat, closed and read-only**, and every message; consent records | the lead, if they had a booking or request |
| **Lead, erased** | the lead | personal data is anonymised | as above | opt-out record (hashed) | **no one**: an erased person is not messaged |
| **Viewing** | none (status becomes cancelled) | nothing | its bookings and their requests | the viewing row | booked leads |
| **Teammate** | the account | nothing | stale proposals of theirs | their audit history | no one; hosts are listed for you to tell |

A teammate's removal also hands their open chats back to the assistant, leaves their upcoming viewings without a host (reported), and cannot remove the last active teammate or yourself.

## Who is told when a listing is removed

One message per lead, for their strongest tie: a **booking**, then a **request**, then **interest**.

- A lead who only had the listing *pitched* to them is not told.
- Leads who only showed interest are **not** told if the listing was already **sold**, or their chat is **closed**. A sold listing being tidied away is not news.
- Leads who **opted out** are never messaged. The dialog and the report list them.
- Each notice is a plain system message in that lead's chat, so the assistant and staff see it in the history, and the shortlist entry becomes `UNAVAILABLE` so the assistant will not offer it again.

## Edge cases that are handled

| Situation | Behaviour |
|---|---|
| Lead has a booking at an open house | Their booking is cancelled; the open house and other attendees are untouched. |
| Lead is mid-handoff or chat is with a human | The chat is closed, the handoff resolved, ownership released. |
| Someone writes in again from a deleted lead's number | A new lead and a new chat are created. The old chat stays closed. |
| Staff try to message a deleted lead | Refused: the chat is read-only. |
| Bulk deleting several listings | Handled one by one, each audited; a lead tied to two of them gets two messages. |
| A delete is refused (yourself, last teammate) | Reported by name; the others still go through. |
| Pending assistant proposals about the removed thing | Dismissed with a reason, so they cannot be approved later. |
| Staff untick "tell people" | Cancellations still happen. The report lists who was **not** told. |

## Not handled (by design or not yet)

- Changing a listing's status to *sold* or *under offer* does not message anyone. Only removal does.
- There is no restore button. The rows are kept, so a restore is a data operation.
- On real WhatsApp, a notice to someone outside the 24-hour window must be an approved template. The demo simulates delivery.
- Teammates who host a cancelled viewing are named, not messaged.

See the [guide](../guides/listings-and-knowledge.md#delete-one-or-many) for the screens and [ADR 0017](../adr/0017-removals-keep-chats-and-tell-people.md) for the reasoning.

## Do not message

Staff can stop all messages to a lead without deleting them. Open the lead and use **Do not message**. It has the same effect as the lead texting STOP: the assistant and staff cannot send to them, removal notices skip them, and their own messages are still stored and shown.

It is recorded in the consent history as a staff action with your name and an optional reason, and in the audit log. **Allow messages again** reverses it, with a confirmation, because the person has not opted back in themselves.
