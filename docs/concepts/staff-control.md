# Staff control

The system is designed so a human can always see, steer and override the assistant.

## The inbox

A live inbox over WebSockets shows who needs a person: conversations waiting for a human, viewing requests waiting for times, and urgent handoffs. Staff can take over a chat (the assistant goes silent), hand it back, or close it.

## Handoffs have reasons

A handoff is never "an error occurred". It records what the lead wants, what the assistant already did, and what a human must do next, with a category and priority. Overdue handoffs trigger one polite "thanks for your patience" to the lead and escalate to urgent.

## Instructions

Staff notes are authoritative, audited, revocable and never deleted. Four hard rails hold regardless: opt-out, the WhatsApp 24-hour window, data integrity, and other leads' personal data. [ADR 7](../adr/0007-staff-instructions-are-authoritative.md). A specific note can also authorise scheduling. [ADR 14](../adr/0014-instructions-authorise-scheduling.md)

## The staff assistant

A separate assistant for staff: reads are free, every change is a proposal a human approves. [ADR 13](../adr/0013-staff-assistant-proposes-humans-approve.md)

## Audit

Every write from the UI, and every action approved through the assistant, writes an audit entry with the person, the object and what changed.

## Honest identity

The assistant introduces itself as a virtual assistant that a human team supports, and never denies being an AI. Natural pacing between messages is allowed; pretending to be a person is not. [ADR 10](../adr/0010-identity-and-pacing.md)
