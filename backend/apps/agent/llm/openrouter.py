from __future__ import annotations

import json
from typing import Any

import httpx
from django.conf import settings

from apps.agent.domain.enums import ErrorCode
from apps.agent.llm.base import LLMError, LLMRequest, LLMResponse, ToolCallRequest

URL = "https://openrouter.ai/api/v1/chat/completions"


class OpenRouterClient:
    """OpenAI-compatible chat completions with function calling."""

    def __init__(self, api_key: str | None = None, client: httpx.Client | None = None) -> None:
        self._key = api_key or settings.OPENROUTER_API_KEY
        self._http = client or httpx.Client()

    def complete(self, request: LLMRequest) -> LLMResponse:
        body: dict[str, Any] = {
            "model": request.model,
            "temperature": request.temperature,
            "max_tokens": request.max_tokens,
            "messages": [{"role": "system", "content": request.system}, *_to_openai(request.messages)],
        }
        if request.tools:
            body["tools"] = [
                {
                    "type": "function",
                    "function": {"name": t.name, "description": t.description, "parameters": t.parameters},
                }
                for t in request.tools
            ]
            body["tool_choice"] = "auto"
        try:
            response = self._http.post(
                URL,
                json=body,
                timeout=request.timeout,
                headers={"Authorization": f"Bearer {self._key}", "X-Title": "Concierge"},
            )
        except httpx.TimeoutException as exc:
            raise LLMError(ErrorCode.PROVIDER_TIMEOUT, str(exc)) from exc
        except httpx.TransportError as exc:
            raise LLMError(ErrorCode.PROVIDER_5XX, str(exc)) from exc
        if response.status_code == 429:
            raise LLMError(ErrorCode.PROVIDER_RATE_LIMIT, "rate limited", _retry_after(response))
        if response.status_code >= 500:
            raise LLMError(ErrorCode.PROVIDER_5XX, f"HTTP {response.status_code}")
        if response.status_code == 400 and "context" in response.text.lower():
            raise LLMError(ErrorCode.CONTEXT_TOO_LONG, response.text[:200])
        if response.status_code >= 400:
            raise LLMError(ErrorCode.INVALID_OUTPUT, f"HTTP {response.status_code}: {response.text[:200]}")
        try:
            data = response.json()
            message = data["choices"][0]["message"]
            calls = [
                ToolCallRequest(c["id"], c["function"]["name"], json.loads(c["function"]["arguments"] or "{}"))
                for c in message.get("tool_calls") or []
            ]
        except (KeyError, IndexError, ValueError, TypeError) as exc:
            raise LLMError(ErrorCode.INVALID_OUTPUT, "unparseable provider response") from exc
        usage = data.get("usage", {})
        return LLMResponse(
            text=message.get("content") or "",
            tool_calls=calls,
            model=data.get("model", request.model),
            input_tokens=usage.get("prompt_tokens", 0),
            output_tokens=usage.get("completion_tokens", 0),
        )


def _to_openai(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for m in messages:
        if m["role"] == "assistant" and m.get("tool_calls"):
            out.append(
                {
                    "role": "assistant",
                    "content": m.get("content") or None,
                    "tool_calls": [
                        {
                            "id": c["id"],
                            "type": "function",
                            "function": {"name": c["name"], "arguments": json.dumps(c["arguments"])},
                        }
                        for c in m["tool_calls"]
                    ],
                }
            )
        else:
            out.append(m)
    return out


def _retry_after(response: httpx.Response) -> float | None:
    try:
        return float(response.headers.get("Retry-After", ""))
    except ValueError:
        return None
