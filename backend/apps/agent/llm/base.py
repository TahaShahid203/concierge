"""One interface for every model provider. Adapters translate; nothing else knows provider details."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol

from apps.agent.domain.enums import ErrorCode


@dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str
    parameters: dict[str, Any]


@dataclass(frozen=True)
class ToolCallRequest:
    id: str
    name: str
    arguments: dict[str, Any]


@dataclass
class LLMRequest:
    system: str
    messages: list[dict[str, Any]]
    tools: list[ToolSpec] = field(default_factory=list)
    model: str = ""
    temperature: float = 0.2
    max_tokens: int = 1024
    timeout: float = 45.0


@dataclass
class LLMResponse:
    text: str = ""
    tool_calls: list[ToolCallRequest] = field(default_factory=list)
    input_tokens: int = 0
    output_tokens: int = 0
    model: str = ""


class LLMError(Exception):
    def __init__(self, code: ErrorCode, message: str = "", retry_after: float | None = None) -> None:
        super().__init__(message or code.value)
        self.code = code
        self.retry_after = retry_after


class LLMClient(Protocol):
    def complete(self, request: LLMRequest) -> LLMResponse: ...
