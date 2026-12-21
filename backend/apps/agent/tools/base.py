"""The tool harness: every model-proposed action passes through here. The model proposes; code decides."""

from __future__ import annotations

import datetime as dt
import re
from dataclasses import dataclass, field
from typing import Any, ClassVar

from pydantic import BaseModel

from apps.agent.domain.enums import Intent
from apps.agent.domain.schemas import IntentDecl
from apps.agent.llm.base import ToolSpec


class ToolReject(Exception):
    """A normal, recoverable refusal. The model sees code + message and may correct itself."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass
class ToolContext:
    """Everything a tool may touch. Identity (conversation, lead) comes from here, never from the model."""

    conversation: Any
    lead: Any
    run: Any
    now: dt.datetime
    timezone: str
    batch_texts: list[str]
    lead_texts: list[str]  # batch + recent lead history, for evidence checks
    classifier: Any = None
    declared: list[IntentDecl] = field(default_factory=list)
    allowed_intents: list[Intent] = field(default_factory=list)
    secret_grants: set[int] = field(default_factory=set)
    result_texts: list[str] = field(default_factory=list)  # rendered OK results: allowed fact sources
    returned_listings: list[dict[str, str]] = field(default_factory=list)
    ok_calls: list[tuple[str, dict[str, Any]]] = field(default_factory=list)
    pending_handoff: dict[str, Any] | None = None
    pending_form: bool = False
    lead_facts_changed: bool = False
    handoff_rejections: int = 0
    form_eligible: bool = False
    asks_booking: bool = False
    batch_reply_to_ids: list[int] = field(default_factory=list)
    instructions: list[Any] = field(default_factory=list)  # ACTIVE staff instructions (authorise staff tools)

    def resolve_listing(self, ref: str) -> Any:
        from apps.conversations.models import ConversationListing

        match = re.fullmatch(r"[Ll](\d+)", ref.strip())
        if not match:
            raise ToolReject("UNKNOWN_REF", f"{ref!r} is not a listing ref like L1.")
        row = (
            ConversationListing.objects.filter(conversation=self.conversation, handle=int(match.group(1)))
            .select_related("listing", "listing__area")
            .first()
        )
        if row is None:
            raise ToolReject("UNKNOWN_REF", f"{ref} is not in this conversation's shortlist. Search first.")
        return row.listing

    def resolve_request(self, ref: str) -> Any:
        from apps.viewings.models import ViewingRequest

        match = re.fullmatch(r"[Rr](\d+)", ref.strip())
        request = (
            ViewingRequest.objects.filter(pk=int(match.group(1)), lead=self.lead)
            .select_related("listing", "viewing")
            .first()
            if match
            else None
        )
        if request is None:
            raise ToolReject("UNKNOWN_REF", f"{ref!r} is not one of this lead's viewing requests.")
        return request


class Tool:
    name: ClassVar[str]
    description: ClassVar[str]
    Args: ClassVar[type[BaseModel]]

    def execute(self, ctx: ToolContext, args: BaseModel) -> dict[str, Any]:
        raise NotImplementedError

    @classmethod
    def spec(cls) -> ToolSpec:
        return ToolSpec(cls.name, cls.description, inline_schema(cls.Args.model_json_schema()))


def inline_schema(schema: dict[str, Any]) -> dict[str, Any]:
    """Resolve $ref/$defs so every provider can read the schema."""
    defs = schema.get("$defs", {})

    def walk(node: Any) -> Any:
        if isinstance(node, dict):
            if "$ref" in node:
                return walk(defs[node["$ref"].split("/")[-1]])
            return {k: walk(v) for k, v in node.items() if k not in {"$defs", "title"}}
        if isinstance(node, list):
            return [walk(v) for v in node]
        return node

    return walk(schema)  # type: ignore[no-any-return]


def normalise(text: str) -> str:
    return re.sub(r"\W+", " ", text.lower()).strip()


def quote_in_texts(quote: str, texts: list[str]) -> bool:
    target = normalise(quote)
    return bool(target) and any(target in normalise(t) for t in texts)
