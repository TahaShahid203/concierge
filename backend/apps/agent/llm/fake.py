"""Scripted model for tests: returns prepared responses in order and records every request."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from apps.agent.llm.base import LLMError, LLMRequest, LLMResponse, ToolCallRequest


def call(name: str, **arguments: Any) -> ToolCallRequest:
    return ToolCallRequest(id=f"call_{name}_{len(arguments)}", name=name, arguments=arguments)


class ScriptedLLM:
    def __init__(self, script: list[LLMResponse | LLMError | Callable[[LLMRequest], LLMResponse]]) -> None:
        self._script = list(script)
        self.requests: list[LLMRequest] = []

    def complete(self, request: LLMRequest) -> LLMResponse:
        self.requests.append(request)
        if not self._script:
            raise AssertionError("ScriptedLLM ran out of responses")
        step = self._script.pop(0)
        if isinstance(step, LLMError):
            raise step
        return step(request) if callable(step) else step


def turn(*calls: ToolCallRequest, text: str = "") -> LLMResponse:
    return LLMResponse(text=text, tool_calls=list(calls), input_tokens=100, output_tokens=20, model="scripted")
