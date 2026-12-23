# 0011. Opt-out is whole-message STOP, STOPALL or UNSUBSCRIBE

Status: accepted

## Context
The usual keyword list includes CANCEL, which would unsubscribe a lead who only wants to cancel a viewing.

## Decision
Exact whole-message match, handled before the agent sees the text. The agent can never opt anyone out; 'stop texting me' becomes a handoff for staff to decide.

## Rejected
Substring matching or the full SMS keyword list.

## Trade-off
A lead typing 'end' is not unsubscribed automatically.
