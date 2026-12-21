#!/usr/bin/env python3
"""Generate the reference pages from the code, so the docs cannot drift.

Needs the stack running (docker compose up). Writes docs/reference/{tools,api,data-model,configuration,prompts,measured}.md."""

import json
import pathlib
import re
import subprocess

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "docs" / "reference"
OUT.mkdir(parents=True, exist_ok=True)


def compose(*args: str, stdin=None) -> str:
    return subprocess.run(["docker", "compose", *args], cwd=ROOT, input=stdin, capture_output=True, text=True, check=True).stdout


def md(name: str, text: str) -> None:
    (OUT / name).write_text(text.rstrip() + "\n")


# --- tools -----------------------------------------------------------------------------------------
dump = """
import json
from apps.agent.tools.registry import ALL_TOOLS
out = []
for n, t in sorted(ALL_TOOLS.items()):
    a = getattr(t, 'Args', None); props = []
    if a:
        sch = a.model_json_schema(); req = set(sch.get('required', []))
        for k, v in sch.get('properties', {}).items():
            ty = v.get('type') or ('enum' if 'enum' in v else '|'.join(str(x.get('type', '?')) for x in v.get('anyOf', [])) or 'any')
            if 'enum' in v: ty = ' | '.join(map(str, v['enum']))
            props.append({'name': k, 'type': str(ty), 'required': k in req, 'desc': v.get('description', '')})
    out.append({'name': n, 'desc': t.description, 'args': props})
print('@@JSON@@' + json.dumps(out))
"""
tools = json.loads(compose("exec", "-T", "web", "python", "manage.py", "shell", stdin=dump).split("@@JSON@@")[1].splitlines()[0])
STAFF = {"create_open_house", "offer_viewing_time"}
lines = ["# Agent tools", "", "!!! info \"Generated\"", "    This page is generated from the tool registry by `scripts/gen_reference.py`. Run `make docs` to refresh it.", "",
         f"The lead-facing agent has **{len(tools)} tools** plus the terminal pseudo-tool `final_answer`. Tools are validated, scoped to the current lead, and offered to the model only when they make sense for the conversation's state. See [The agent harness](../concepts/agent-harness.md).", ""]
for t in tools:
    badge = " *(only while a staff instruction is active)*" if t["name"] in STAFF else ""
    lines += [f"## `{t['name']}`{badge}", "", t["desc"], ""]
    if t["args"]:
        lines += ["| Argument | Type | Required | Description |", "|---|---|---|---|"]
        lines += [f"| `{a['name']}` | `{a['type'].replace('|', '/')}` | {'yes' if a['required'] else 'no'} | {a['desc'] or ''} |" for a in t["args"]]
        lines.append("")
md("tools.md", "\n".join(lines))

# --- HTTP API --------------------------------------------------------------------------------------
spec = json.loads(compose("exec", "-T", "web", "python", "manage.py", "spectacular", "--format", "openapi-json"))
groups = {}
for path, ops in spec["paths"].items():
    seg = path.strip("/").split("/")
    group = seg[1] if len(seg) > 1 else seg[0]
    for method, op in ops.items():
        if method in {"get", "post", "put", "patch", "delete"}:
            groups.setdefault(group, []).append((method.upper(), path, (op.get("summary") or op.get("description") or "").split("\n")[0]))
lines = ["# HTTP API", "", "!!! info \"Generated\"", "    Generated from the OpenAPI schema (`manage.py spectacular`). The staff UI is the main client. The interactive schema is served by the running backend.", "",
         "All endpoints require a staff session unless noted. Writes go through the service layer, which enforces state machines and writes audit entries.", ""]
for g in sorted(groups):
    lines += [f"## {g}", "", "| Method | Path | Notes |", "|---|---|---|"] + [f"| `{m}` | `{p}` | {s} |" for m, p, s in sorted(groups[g], key=lambda x: (x[1], x[0]))] + [""]
md("api.md", "\n".join(lines))

# --- data model ------------------------------------------------------------------------------------
schema = json.loads((ROOT / "docs/data/schema.json").read_text())
lines = ["# Data model", "", "!!! info \"Generated\"", "    Generated from the Django models by `manage.py gen_docs`.", "",
         "![Entity relationship diagram](../img/erd.svg)", "",
         f"{len(schema)} models. Conventions: singular names, uppercase enum values enforced by `CHECK` constraints, soft deletes on records people care about, and Postgres exclusion constraints so overlapping viewings are impossible even under a race.", ""]
for name, m in schema.items():
    lines += [f"## {name}", "", f"App: `{m['app']}`", "", "| Field | Type |", "|---|---|"] + [f"| `{f['name']}`{' (pk)' if f.get('pk') else ''} | {f['type']} |" for f in m["fields"]]
    rel = [f"`{r.get('field')}` → **{r.get('to') or r.get('target')}**" for r in m.get("relations", [])]
    if rel:
        lines += ["", "Relations: " + ", ".join(rel)]
    lines.append("")
md("data-model.md", "\n".join(lines))

# --- configuration ---------------------------------------------------------------------------------
DESC = {"DJANGO_SETTINGS_MODULE": "Which settings module to load (`config.settings.dev` locally).", "SECRET_KEY": "Django secret. Never commit a real one.", "DEBUG": "Debug mode (dev only).",
 "DATABASE_URL": "Postgres connection string (needs pgvector).", "REDIS_URL": "Redis for queues, locks and the channel layer.", "CHANNEL": "`SIMULATOR` (default) or `TWILIO_WHATSAPP`.",
 "SIMULATOR_SECRET": "Signing secret for the built-in WhatsApp simulator.", "LLM_PROVIDER": "`FAKE` (rule-based stand-in), `OPENROUTER` or `ANTHROPIC`.",
 "OPENROUTER_API_KEY": "Key for OpenRouter. Free models work, slowly.", "ANTHROPIC_API_KEY": "Key for the Anthropic API.", "AGENT_MODEL": "Model for the lead-facing agent and the staff assistant.",
 "CLASSIFIER_MODEL": "Model for the confirmation classifier.", "SUMMARY_MODEL": "Model for rolling conversation summaries.", "JUDGE_MODEL": "Model used by the eval judge.", "FALLBACK_MODEL": "Tried after repeated failures. Empty disables it.",
 "EMBEDDING_MODEL": "Embedding model name (prose search only).", "EMBEDDER": "`HASH` (offline, deterministic) or a real embedder.", "SIM_CLOCK_ENABLED": "Lets the demo UI move time forward.",
 "SIMULATOR_UI_ENABLED": "Serve the simulator UI.", "INTERNAL_BASE_URL": "How workers reach the web service.", "PUBLIC_BASE_URL": "Public URL used in generated links.",
 "TWILIO_AUTH_TOKEN": "Twilio auth token (only with `CHANNEL=TWILIO_WHATSAPP`).", "TWILIO_ACCOUNT_SID": "Twilio account SID.", "TWILIO_WHATSAPP_FROM": "Sender number, `whatsapp:+...`.", "ALLOWED_HOSTS": "Comma-separated host names Django accepts."}
rows = []
for line in (ROOT / ".env.example").read_text().splitlines():
    m = re.match(r"^([A-Z_]+)=(.*)$", line)
    if m:
        k, v = m.groups()
        rows.append(f"| `{k}` | `{v or '(empty)'}` | {DESC.get(k, '')} |")
md("configuration.md", "# Configuration\n\nEverything is configured with environment variables. Copy `.env.example` to `.env`; real secrets never go in git.\n\n!!! info \"Generated\"\n    The table comes from `.env.example`.\n\n| Variable | Example value | What it does |\n|---|---|---|\n" + "\n".join(rows) +
   "\n\n!!! tip \"Models are config, never constants\"\n    Every model role (agent, classifier, summary, judge, fallback) is its own variable, so you can change provider or model without touching code.\n")

# --- prompts ---------------------------------------------------------------------------------------
lock = json.loads((ROOT / "backend/apps/agent/prompts/PROMPTS_LOCK.json").read_text())
PURPOSE = {"core": "Role, tone, and the non-negotiable rules.", "access_rules": "When access details may be shared.", "classifier": "The narrow ACCEPTS / DOES_NOT_ACCEPT / UNCERTAIN judge.", "handoff": "How and why to hand a conversation to a human.",
 "multi_listing": "Using shortlist handles (L1, L2) correctly.", "offer_handling": "Responding to staff-offered viewing times.", "qualification": "Gathering budget, bedrooms, areas and timeline.", "staff_actions": "Scheduling tools, only while a staff instruction is active.",
 "staff_assistant": "The staff-facing assistant.", "summarizer": "Rolling conversation summaries.", "viewing_flow": "Arranging private viewings and open houses."}
md("prompts.md", "# Prompts\n\nPrompts are versioned files in `backend/apps/agent/prompts/`, composed per turn from only the modules that apply (see [The agent harness](../concepts/agent-harness.md)).\n\n!!! info \"Change control\"\n    `PROMPTS_LOCK.json` stores a hash and version for each module. A test fails if a prompt changes without a version bump, so every prompt change is deliberate and reviewable.\n\n| Module | Version | Purpose | Hash |\n|---|---|---|---|\n" +
   "\n".join(f"| `{k}` | {v['version']} | {PURPOSE.get(k, '')} | `{v['sha256'][:10]}` |" for k, v in sorted(lock.items())))

# --- measured --------------------------------------------------------------------------------------
m = json.loads((ROOT / "docs/measured.json").read_text())
ld, ev, ch = m["load_test"], m["eval_stand_in"], m["chaos_test"]
lp = m.get("live_model_pass", {})
md("measured.md", f"""# Measured results

Every number here comes from a script in the repo. Measured {m['measured_on']} on: {m['environment']}.

## Load

| | |
|---|---|
| Leads at once | {ld['leads']} at concurrency {ld['concurrency']} |
| Answered | **{ld['answered']}** |
| Webhook acknowledged (p50 / p95) | {ld['edge_ack_p50_ms']} ms / {ld['edge_ack_p95_ms']} ms |
| Reply ready (p50 / p95) | {ld['reply_ready_p50_s']} s / {ld['reply_ready_p95_s']} s |

{ld['note']}.

## Chaos

**{ch['result']}.** {ch['detail']}.

## Tests

| | |
|---|---|
| Backend | {m['tests']['backend']} |
| Coverage | {m['tests']['coverage_percent']}% (gate {m['tests']['gate_percent']}%) |
| mypy strict | {m['tests']['mypy_strict']} |
| Lint | ruff {m['tests']['ruff']}; import-linter {m['tests']['import_linter']} |

## Evals (rule-based stand-in)

!!! warning "These are not language-model quality numbers"
    {ev['note']}

| Suite | Result |
|---|---|
| Safety | {ev['safety_violations']} violations |
| Scenario end-state (booking) | {ev['scenario_end_state_booking']} |
| Confirmation classifier false-accept rate | {ev['classifier_false_accept_rate']} |

## A hand-run pass on a real model

{lp.get('what', '')} on `{lp.get('model', '')}`. {lp.get('note', '')}

## Bugs that testing found

""" + "\n".join(f"- {b}" for b in m["bugs_found_by_testing"]))
print("reference pages written")
