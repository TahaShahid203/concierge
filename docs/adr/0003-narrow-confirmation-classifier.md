# 0003. A narrow classifier decides what counts as 'yes'

Status: accepted

## Context
People say yes in endless ways ('sounds good', thumbs up, other languages). A fixed phrase list rejects real yeses.

## Decision
A separate tiny model call sees only the pending confirmation and the lead's reply and returns ACCEPTS, DOES_NOT_ACCEPT or UNCERTAIN plus an exact quote. Code verifies the quote, the target, staleness and conflicts. Uncertain means ask again.

## Rejected
Strict phrase matching; letting the main model decide.

## Trade-off
One extra cheap call per confirmation. It has its own eval set and a measured false-accept rate.
