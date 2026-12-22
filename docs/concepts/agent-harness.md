# The agent harness

The harness is the code around the model that makes it safe to use. It is a plain Python loop, not a framework. [ADR 6](../adr/0006-plain-python-agent-loop.md)

## Declare intents first

Before using any tool, the model must list every intent in the lead's message (for example `VIEWING_REQUEST`, `ACCESS_QUESTION`). Its final answer must then give a disposition for each: done, asked for clarification, or handed off.

So "When can I visit and how do I get in?" must both log a viewing request **and** answer the access question. If an intent is left unresolved, the answer is rejected. [ADR 5](../adr/0005-declare-intents-then-verify.md)

## Validated, scoped tools

The agent has [17 tools](../reference/tools.md). Each one:

- validates its inputs and returns structured errors;
- is scoped to the current lead, so there is no tool that touches another lead's data;
- is offered only when it makes sense for the conversation's state (for example, `cancel_viewing` only when something is cancellable).

There is **no booking tool**. See [Booking](booking.md).

## Verify in code

After the model answers, code checks the draft. It is a program, not another model, so it cannot be talked round:

| Check | Blocks |
|---|---|
| Facts | A price, time, date or bed/bath count that no tool returned this turn |
| Intents | An intent that was declared but not resolved |
| Booking claims | "You're booked" when the system has not booked |
| Secrets | An access code the lead has not earned |
| Sensitive asks | Requests for income, credit, ID or bank details |
| Instructions | Repeating staff instructions to the lead |
| Listings | A shortlisted listing that the reply never names |

The model gets one retry with the reasons. If it still fails, a **specific handoff** is created (what the lead wanted, what was done, what a human must do) and the lead receives a holding message.

## Prompts as code

Prompts are versioned files composed per turn from only the modules that apply. A lock file and a test make every change deliberate. See [Prompts](../reference/prompts.md).

## Memory

Conversations keep a rolling summary. Lead facts (budget, bedrooms, areas) are saved only with an evidence quote from the lead's own words.

## Models and failure

Model providers sit behind one interface (OpenRouter, Anthropic, and a scripted fake for tests). Calls have timeouts, retries with backoff, a circuit breaker, and an optional fallback model. A provider outage becomes a specific handoff, never silence. [Configuration](../reference/configuration.md)

## Related

- [Make it fail: the quality gates](../guides/quality-gates.md)
- [Reliability](reliability.md)


## Learning about a new lead

Qualification is a short list of missing fields, built by code (`people/domain/qualification.py`): name first when it is unknown, then budget, bedrooms, area and timeline. The prompt gets that list in order and may ask only for the first one, once per reply. Code limits how often each field is asked, records declines, and computes the qualification status from what was saved. See [Start a chat and capture leads](../guides/start-a-chat.md).

An outbound opening works the same way as a staff instruction: staff (or **New chat**) adds an instruction and runs a turn with no inbound message, and a dedicated line in the prompt tells the model to write the first message.
