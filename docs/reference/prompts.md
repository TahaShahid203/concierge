# Prompts

Prompts are versioned files in `backend/apps/agent/prompts/`, composed per turn from only the modules that apply (see [The agent harness](../concepts/agent-harness.md)).

!!! info "Change control"
    `PROMPTS_LOCK.json` stores a hash and version for each module. A test fails if a prompt changes without a version bump, so every prompt change is deliberate and reviewable.

| Module | Version | Purpose | Hash |
|---|---|---|---|
| `access_rules` | 1 | When access details may be shared. | `3b074cf30b` |
| `classifier` | 1 | The narrow ACCEPTS / DOES_NOT_ACCEPT / UNCERTAIN judge. | `093c9c82fb` |
| `core` | 1 | Role, tone, and the non-negotiable rules. | `cd42c86706` |
| `handoff` | 1 | How and why to hand a conversation to a human. | `053a2eca9b` |
| `multi_listing` | 1 | Using shortlist handles (L1, L2) correctly. | `be571a5d9f` |
| `offer_handling` | 1 | Responding to staff-offered viewing times. | `4e3faaa995` |
| `qualification` | 2 | Gathering budget, bedrooms, areas and timeline. | `d8a9d58407` |
| `staff_actions` | 1 | Scheduling tools, only while a staff instruction is active. | `9341177b34` |
| `staff_assistant` | 1 | The staff-facing assistant. | `dddb52d2af` |
| `summarizer` | 1 | Rolling conversation summaries. | `d6b7286c77` |
| `viewing_flow` | 2 | Arranging private viewings and open houses. | `4777197303` |
