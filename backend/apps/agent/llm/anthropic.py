from __future__ import annotations

from typing import Any

import httpx
from django.conf import settings

from apps.agent.domain.enums import ErrorCode
from apps.agent.llm.base import LLMError, LLMRequest, LLMResponse, ToolCallRequest

URL = "https://api.anthropic.com/v1/messages"


def _to_anthropic(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Internal messages use the OpenAI shape; convert tool calls/results to Anthropic blocks.

    Anthropic rejects a request unless EVERY tool_use is answered by a tool_result in the very next user message
    (OpenAI-style APIs tolerate gaps). A tool call can legitimately end up unanswered (the model answered in the same
    turn, or its final answer was sent back for correction), so missing results are filled in explicitly."""
    out: list[dict[str, Any]] = []
    pending: list[str] = []  # tool_use ids still waiting for a result

    def settle() -> list[dict[str, Any]]:
        blocks = [
            {"type": "tool_result", "tool_use_id": i, "content": '{"ok": false, "message": "Not executed."}'}
            for i in pending
        ]
        pending.clear()
        return blocks

    for m in messages:
        if m["role"] == "assistant" and m.get("tool_calls"):
            if pending:
                out.append({"role": "user", "content": settle()})
            blocks: list[dict[str, Any]] = [{"type": "text", "text": m["content"]}] if m.get("content") else []
            blocks += [
                {"type": "tool_use", "id": c["id"], "name": c["name"], "input": c["arguments"]} for c in m["tool_calls"]
            ]
            pending.extend(c["id"] for c in m["tool_calls"])
            out.append({"role": "assistant", "content": blocks})
        elif m["role"] == "tool":
            block = {"type": "tool_result", "tool_use_id": m["tool_call_id"], "content": m["content"]}
            if m["tool_call_id"] in pending:
                pending.remove(m["tool_call_id"])
            if out and out[-1]["role"] == "user" and isinstance(out[-1]["content"], list):
                out[-1]["content"].append(block)
            else:
                out.append({"role": "user", "content": [block]})
        elif pending:  # plain text follows unanswered tool calls: results first, then the text, in one message
            tail = [*settle(), {"type": "text", "text": m["content"]}]
            if out[-1]["role"] == "user" and isinstance(out[-1]["content"], list):
                out[-1]["content"].extend(tail)
            else:
                out.append({"role": m["role"], "content": tail})
        else:
            out.append({"role": m["role"], "content": m["content"]})
    if pending:
        if out[-1]["role"] == "user" and isinstance(out[-1]["content"], list):
            out[-1]["content"].extend(settle())
        else:
            out.append({"role": "user", "content": settle()})
    return out


class AnthropicClient:
    def __init__(self, api_key: str | None = None, client: httpx.Client | None = None) -> None:
        self._key = api_key or settings.ANTHROPIC_API_KEY
        self._http = client or httpx.Client()

    def complete(self, request: LLMRequest) -> LLMResponse:
        body: dict[str, Any] = {
            "model": request.model,
            "max_tokens": request.max_tokens,
            "system": request.system,
            "messages": _to_anthropic(request.messages),
        }
        if request.tools:
            body["tools"] = [
                {"name": t.name, "description": t.description, "input_schema": t.parameters} for t in request.tools
            ]
        try:
            response = self._http.post(
                URL,
                json=body,
                timeout=request.timeout,
                headers={"x-api-key": self._key, "anthropic-version": "2023-06-01"},
            )
        except httpx.TimeoutException as exc:
            raise LLMError(ErrorCode.PROVIDER_TIMEOUT, str(exc)) from exc
        except httpx.TransportError as exc:
            raise LLMError(ErrorCode.PROVIDER_5XX, str(exc)) from exc
        if response.status_code == 429:
            raise LLMError(ErrorCode.PROVIDER_RATE_LIMIT, "rate limited", _float(response.headers.get("retry-after")))
        if response.status_code >= 500:
            raise LLMError(ErrorCode.PROVIDER_5XX, f"HTTP {response.status_code}")
        if response.status_code >= 400:
            raise LLMError(ErrorCode.INVALID_OUTPUT, f"HTTP {response.status_code}: {response.text[:200]}")
        try:
            data = response.json()
            text = "".join(b["text"] for b in data["content"] if b["type"] == "text")
            calls = [
                ToolCallRequest(b["id"], b["name"], b["input"]) for b in data["content"] if b["type"] == "tool_use"
            ]
        except (KeyError, ValueError, TypeError) as exc:
            raise LLMError(ErrorCode.INVALID_OUTPUT, "unparseable provider response") from exc
        usage = data.get("usage", {})
        return LLMResponse(
            text=text,
            tool_calls=calls,
            model=data.get("model", request.model),
            input_tokens=usage.get("input_tokens", 0),
            output_tokens=usage.get("output_tokens", 0),
        )


def _float(value: str | None) -> float | None:
    try:
        return float(value) if value else None
    except ValueError:
        return None
