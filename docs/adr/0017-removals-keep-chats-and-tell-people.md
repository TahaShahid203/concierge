# 0017 Removals keep every chat, cancel what they held, and tell the people affected

**Status:** accepted · **Date:** 2026-12-22

## Context
Deleting a lead used to hide their conversation, and left their confirmed booking in place for a person who no longer existed. Deleting a listing cancelled open requests but left confirmed bookings "for staff", and nobody was told. A visitor could turn up to a viewing of a home that had been removed, and a hidden chat is lost evidence if there is ever a dispute.

## Decision
One module, `apps.core.removal`, owns every removal. For each it has a read-only `plan_*` (feeds the confirmation dialog, so what you are shown is what will happen) and a transactional `remove_*`:
- **Chats and messages are never hidden or deleted.** Deleting a lead closes their chats and makes them read-only; the inbox's Closed tab still has them.
- **Viewings and requests are cancelled**, including confirmed bookings, which frees the slot. Stale assistant proposals are dismissed.
- **People are told**, with a fixed message the dialog previews, one message per lead for the strongest tie (booking, request, interest). Opted-out leads are never messaged. Staff can untick it, and the report then lists who was not told.
- **Everything is audited**: one entry per request, booking, viewing, message and proposal changed, and a summary on the removed record.
- The delete endpoints return a summary of what happened, which the UI shows.

## Rejected
- *Hide the chat with the lead:* loses history and any "we cancelled your viewing" proof.
- *Leave bookings for staff to cancel by hand:* easy to forget, and the visitor is never told.
- *Always notify, no option:* deleting junk or test data would message real people. The default is on, and the choice is shown with the exact text.
- *Let the model write the notice:* an apology about a cancelled viewing must be accurate and predictable, so it is a template.

## Trade-off
A bulk delete of several listings can message one lead more than once. And a removed lead who writes in again starts a fresh chat beside the closed one.
