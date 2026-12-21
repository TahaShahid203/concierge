# 0005. Intents are declared first and verified in code

Status: accepted

## Context
A compound message ('when can I visit and how do I get in?') must not be half-handled.

## Decision
The model's first call lists the intents. After tools run, code checks that each intent has a matching successful tool call or an honest disposition. A missed one gets one retry, then a specific handoff.

## Rejected
A free-form reply with no structure.

## Trade-off
A model that never declares an intent is invisible to the check; compound-message evals measure it.
