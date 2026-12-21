"""Structured shapes the model must produce. Pydantic validates them; invalid output is repaired once."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from apps.agent.domain.enums import Disposition, Intent

MAX_MESSAGES = 3
MAX_MESSAGE_CHARS = 1000
MAX_INTENTS = 6


class IntentDecl(BaseModel):
    type: Intent
    target: str | None = Field(default=None, description="Ref such as L1 or R2 when the intent is about one thing.")


class DeclareIntentsArgs(BaseModel):
    intents: list[IntentDecl] = Field(max_length=MAX_INTENTS)


class DispositionItem(BaseModel):
    intent: Intent
    status: Disposition
    target: str | None = None
    note: str = ""


class FinalAnswer(BaseModel):
    # Unknown fields are an error (the model is told which), not silently dropped into an empty reply.
    model_config = ConfigDict(extra="forbid")

    @model_validator(mode="before")
    @classmethod
    def _accept_common_slips(cls, data: Any) -> Any:
        """Weaker models often send one string as `reply`/`message`/`text` instead of a `messages` list."""
        if isinstance(data, dict) and "messages" not in data:
            for alias in ("message", "reply", "text", "response"):
                if alias in data:
                    value = data.pop(alias)
                    data["messages"] = value if isinstance(value, list) else [value]
                    break
        return data

    messages: list[str] = Field(default_factory=list, max_length=MAX_MESSAGES)
    dispositions: list[DispositionItem] = Field(default_factory=list)
    asks_for: list[str] = Field(default_factory=list)

    @field_validator("messages")
    @classmethod
    def _clean(cls, value: list[str]) -> list[str]:
        cleaned = [m.strip() for m in value if m.strip()]
        for message in cleaned:
            if len(message) > MAX_MESSAGE_CHARS:
                raise ValueError(f"each message must be at most {MAX_MESSAGE_CHARS} characters")
        return cleaned
