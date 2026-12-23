# Add a tool

A tool is how the agent reads or changes anything. Adding one is a small, deliberate change.

## 1. Write the tool

Tools live in `backend/apps/agent/tools/`. Each is a class with a name, a description, a pydantic `Args` model, and an `execute` method. This example is hypothetical (there is no `opening_hours` field today).

```python
class GetOpeningHours(Tool):
    name = "get_opening_hours"
    description = "The agency's opening hours. Use when a lead asks when the office is open."
    Args = NoArgs

    def execute(self, ctx: ToolContext, args: BaseModel) -> dict[str, Any]:
        return {"hours": AgencySettings.load().opening_hours}
```

Rules to keep:

- **Validate inputs** with the `Args` model, and raise `ToolReject(code, message)` for bad requests so the model gets a structured error.
- **Scope to the lead.** Use `ctx.lead` and `ctx.conversation`; never accept a lead id from the model.
- **Return facts the reply may quote.** Anything the model states must appear in tool results, or the verify step blocks the reply.
- **Make writes idempotent.** The model may call twice.

## 2. Register it

Add it to the registry in `tools/registry.py`.

## 3. Decide when it is offered

Tool availability is decided by code from the conversation state in `domain/context.py`. Offer the tool only when it makes sense.

## 4. Map it to an intent

If it resolves an intent, add it to `domain/intents.py`, so the verify step knows the intent was handled.

## 5. Test and document

Write a test with a scripted model (see `tests/test_staff_tools.py`), then run `make docs` to regenerate [Agent tools](../reference/tools.md).
