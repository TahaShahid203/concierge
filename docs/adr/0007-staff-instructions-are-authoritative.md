# 0007. Staff can steer the agent, within four hard rails

Status: accepted

## Context
A supervisor who sees a mistake must be able to correct course without texting the lead.

## Decision
`@agent ...` creates a StaffInstruction in its own table, so it can never reach the send path. It is authoritative and audited, revoked but never deleted. Opt-out, the WhatsApp 24 h window, data integrity and other leads' personal data cannot be overridden.

## Rejected
Treating staff text as untrusted advice.

## Trade-off
Staff are accountable; every use is recorded.

## Addendum: instructions can authorise scheduling
Two tools, `create_open_house` and `offer_viewing_time`, exist only while a staff instruction is active, and each call must be backed by an instruction that names the exact weekday (or date) and the time (`agent/domain/instruction_auth.py`). A lead can never trigger them; a vague note is refused. The instruction's author becomes the host or offerer and the audit log records that the agent acted for them.
