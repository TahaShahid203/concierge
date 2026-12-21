# Run the quality gates

All commands run in Docker so the Python version matches CI.

```bash
make lint        # ruff
make typecheck   # mypy --strict and import-linter
make test        # pytest on real Postgres, 85% coverage gate
make evals       # deterministic evals with a regression gate
```

## Live scripts

These need the stack running and exercise the real services.

| Command | What it proves |
|---|---|
| `make smoke` | A full lead → agent → staff → booking journey over real HTTP |
| `make load` | 40 leads at once: acknowledgement and reply times |
| `make chaos` | Kills workers and restarts Redis and Postgres, then counts lost messages |

!!! warning "Live scripts use your model"
    With a real provider configured, `smoke` and `load` make real model calls. Switch `LLM_PROVIDER=FAKE` first if you want them free.

## Change a prompt safely

1. Edit a file in `backend/apps/agent/prompts/`.
2. Bump its `version:` line.
3. Run `manage.py prompt_lock` to update `PROMPTS_LOCK.json`.
4. Run `make test evals`.

A test fails if a prompt changed without a version bump.

## Interpret eval numbers

The eval suite runs against the rule-based stand-in by default. Those results check the plumbing and the safety harness. They are **not** language-model quality scores. See [Measured results](../reference/measured.md).
