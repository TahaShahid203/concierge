# 0002. The model has no booking tool

Status: accepted

## Context
A hallucinated or manipulated 'booking' would cost the agency trust and a viewing slot.

## Decision
Bookings are created only by the viewing-request state machine, after a confirmation message written by code and a checked YES. The database rejects overlapping viewings with a Postgres exclusion constraint.

## Rejected
A `book_viewing` tool guarded by prompt rules.

## Trade-off
More states to build and test; far smaller blast radius.
