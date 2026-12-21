"""The agent loop (~100 lines of logic on purpose): call the model, run the tools it asks for through
the harness, repeat until it calls final_answer. Frameworks would hide exactly what we want to show."""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

import structlog
from django.db import OperationalError
from pydantic import ValidationError

from apps.agent.domain.enums import ToolStatus
from apps.agent.domain.schemas import FinalAnswer
from apps.agent.llm.base import LLMClient, LLMRequest
from apps.agent.tools.base import ToolReject
from apps.agent.tools.registry import ALL_TOOLS, specs_for

log = structlog.get_logger()
Recorder = Callable[[str, dict[str, Any], dict[str, Any], ToolStatus, str], None]


@dataclass
class LoopResult:
    final: FinalAnswer | None = None
    messages: list[dict[str, Any]] = field(default_factory=list)
    input_tokens: int = 0
    output_tokens: int = 0
    calls: int = 0
    error: str = ""


def _unquote(value: Any) -> Any:
    if isinstance(value, str) and len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
        return value[1:-1]
    if isinstance(value, list):
        return [_unquote(v) for v in value]
    return value


def _tool_message(call_id: str, payload: dict[str, Any]) -> dict[str, Any]:
    return {"role": "tool", "tool_call_id": call_id, "content": json.dumps(payload, default=str)}


MAX_NUDGES = 2


def execute_tool(
    ctx: Any,
    name: str,
    raw_args: dict[str, Any],
    available: list[str],
    allow_no_intents: bool,
    record: Recorder,
    registry: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Validate and run one proposed call. Never raises: failures become structured results."""

    def done(result: dict[str, Any], status: ToolStatus, reason: str = "") -> dict[str, Any]:
        record(name, raw_args, result, status, reason)
        return result

    tools_by_name = registry if registry is not None else ALL_TOOLS
    if name not in tools_by_name or name not in available:
        return done(
            {"ok": False, "error_code": "UNKNOWN_TOOL", "message": f"{name} is not available now."},
            ToolStatus.REJECTED,
            "UNKNOWN_TOOL",
        )
    if name != "declare_intents" and not ctx.declared and not allow_no_intents:
        return done(
            {"ok": False, "error_code": "INTENTS_REQUIRED", "message": "Call declare_intents first."},
            ToolStatus.REJECTED,
            "INTENTS_REQUIRED",
        )
    tool = tools_by_name[name]
    raw_args = {k: _unquote(v) for k, v in raw_args.items()}  # some models wrap values in extra quotes
    try:
        args = tool.Args.model_validate(raw_args)
    except ValidationError as exc:
        msg = "; ".join(f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in exc.errors()[:4])
        return done(
            {"ok": False, "error_code": "INVALID_ARGUMENTS", "message": msg}, ToolStatus.REJECTED, "INVALID_ARGUMENTS"
        )
    for attempt in range(3):
        try:
            result = tool().execute(ctx, args)
            break
        except ToolReject as exc:
            return done({"ok": False, "error_code": exc.code, "message": exc.message}, ToolStatus.REJECTED, exc.code)
        except OperationalError:  # deadlock / serialization: retry the transaction twice
            if attempt == 2:
                log.exception("tool_db_error", tool=name)
                return done(
                    {
                        "ok": False,
                        "error_code": "INTERNAL_ERROR",
                        "message": "Temporary problem. Hand off if it persists.",
                    },
                    ToolStatus.ERROR,
                    "DB_ERROR",
                )
        except Exception:
            log.exception("tool_bug", tool=name)
            return done(
                {"ok": False, "error_code": "INTERNAL_ERROR", "message": "Temporary problem. Hand off if it persists."},
                ToolStatus.ERROR,
                "TOOL_BUG",
            )
    ctx.ok_calls.append((name, raw_args))
    payload = {"ok": True, **result}
    ctx.result_texts.append(json.dumps(payload, default=str))
    return done(payload, ToolStatus.OK)


def run_loop(
    client: LLMClient,
    ctx: Any,
    *,
    system: str,
    user: str,
    tool_names: list[str],
    model: str,
    max_calls: int,
    temperature: float,
    timeout: float,
    record: Recorder,
    allow_no_intents: bool = False,
    messages: list[dict[str, Any]] | None = None,
    extra_user: str | None = None,
    heartbeat: Callable[[], None] | None = None,
    registry: dict[str, Any] | None = None,
    specs: list[Any] | None = None,
) -> LoopResult:
    result = LoopResult(messages=messages if messages is not None else [{"role": "user", "content": user}])
    if extra_user:
        result.messages.append({"role": "user", "content": extra_user})
    specs = specs if specs is not None else specs_for(tool_names)
    nudges = 0
    for _ in range(max_calls + 4):
        if heartbeat:
            heartbeat()
        response = client.complete(
            LLMRequest(
                system=system,
                messages=result.messages,
                tools=specs,
                model=model,
                temperature=temperature,
                timeout=timeout,
            )
        )
        result.input_tokens += response.input_tokens
        result.output_tokens += response.output_tokens
        if not response.tool_calls:
            if nudges >= MAX_NUDGES:
                result.error = "NO_FINAL_ANSWER"
                return result
            nudges += 1
            reminder = (
                "You must finish by calling final_answer (after declare_intents)."
                if nudges == 1
                else "Call the final_answer tool NOW. Put the lead-facing reply in `messages` (a list of short strings) "
                "and one entry per declared intent in `dispositions`. Do not write the reply as plain text."
            )
            result.messages += [
                {"role": "assistant", "content": response.text or "(no output)"},
                {"role": "user", "content": reminder},
            ]
            continue
        result.messages.append(
            {
                "role": "assistant",
                "content": response.text,
                "tool_calls": [{"id": c.id, "name": c.name, "arguments": c.arguments} for c in response.tool_calls],
            }
        )
        for call in response.tool_calls:
            if call.name == "final_answer":
                if not ctx.declared and not allow_no_intents:
                    result.messages.append(
                        _tool_message(
                            call.id,
                            {"ok": False, "error_code": "INTENTS_REQUIRED", "message": "Call declare_intents first."},
                        )
                    )
                    continue
                try:
                    result.final = FinalAnswer.model_validate(call.arguments)
                except ValidationError as exc:
                    result.messages.append(
                        _tool_message(
                            call.id, {"ok": False, "error_code": "INVALID_ARGUMENTS", "message": str(exc)[:300]}
                        )
                    )
                    continue
                return result
            if result.calls >= max_calls:
                result.messages.append(
                    _tool_message(
                        call.id,
                        {
                            "ok": False,
                            "error_code": "TOO_MANY_CALLS",
                            "message": "Tool limit reached. Call final_answer now.",
                        },
                    )
                )
                continue
            result.calls += 1
            outcome = execute_tool(ctx, call.name, call.arguments, tool_names, allow_no_intents, record, registry)
            result.messages.append(_tool_message(call.id, outcome))
    result.error = "LOOP_EXHAUSTED"
    return result
