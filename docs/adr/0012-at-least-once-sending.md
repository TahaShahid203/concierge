# 0012. Sending is at-least-once

Status: accepted

## Context
Providers give no dedupe key for sends, so a crash between 'sent' and 'saved' is ambiguous.

## Decision
Pending replies are re-sent by a sweeper. A rare duplicate is accepted; a lost reply is not.

## Rejected
At-most-once.

## Trade-off
Documented as a limit.
