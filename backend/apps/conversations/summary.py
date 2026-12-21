"""Rolling conversation summary: written off the hot path by a cheap model, versioned, never trusted for facts."""

from __future__ import annotations

import structlog
from django.conf import settings

from apps.agent import prompts
from apps.agent.llm.base import LLMError, LLMRequest
from apps.agent.llm.factory import get_llm
from apps.agent.state import HISTORY_MESSAGES
from apps.conversations import services as conv
from apps.conversations.domain.enums import Direction
from apps.conversations.models import Conversation, Message

log = structlog.get_logger()
MIN_NEW_MESSAGES = 6


def messages_to_summarise(conversation: Conversation) -> list[Message]:
    """Messages older than the history window that no summary covers yet."""
    latest = conv.latest_summary(conversation)
    covered_until = latest.through_message_id if latest and latest.through_message_id else 0
    window = list(
        Message.objects.filter(conversation=conversation)
        .order_by("-created_at", "-id")
        .values_list("id", flat=True)[:HISTORY_MESSAGES]
    )
    if len(window) < HISTORY_MESSAGES:
        return []
    return list(
        Message.objects.filter(conversation=conversation, id__gt=covered_until)
        .exclude(id__in=window)
        .exclude(gate_outcome__in=["OPT_OUT", "OPT_IN"])
        .order_by("created_at", "id")
    )


def summarise(conversation: Conversation, *, force: bool = False) -> bool:
    pending = (
        messages_to_summarise(conversation)
        if not force
        else list(Message.objects.filter(conversation=conversation).order_by("created_at", "id"))
    )
    if not pending or (not force and len(pending) < MIN_NEW_MESSAGES):
        return False
    latest = conv.latest_summary(conversation)
    lines = "\n".join(f"{m.sender}: {m.body[:300]}" for m in pending if m.sender != "SYSTEM")
    prompt = prompts.render("summarizer", previous=latest.text if latest else "(none)", messages=lines)
    try:
        response = get_llm().complete(
            LLMRequest(
                system=prompt.text,
                messages=[{"role": "user", "content": "Write the updated summary."}],
                model=settings.SUMMARY_MODEL,
                temperature=0.1,
                max_tokens=500,
            )
        )
    except LLMError:
        log.warning("summary_failed", conversation_id=conversation.pk)
        return False  # replies are never blocked by a failed summary job
    if not response.text.strip():
        return False
    conv.add_summary(
        conversation,
        response.text.strip(),
        pending[-1],
        model=settings.SUMMARY_MODEL,
        prompt_version=f"summarizer@{prompt.version}",
    )
    return True


def conversations_needing_summary() -> list[int]:
    ids = []
    for conversation in Conversation.objects.filter(message_count__gte=HISTORY_MESSAGES + MIN_NEW_MESSAGES):
        if len(messages_to_summarise(conversation)) >= MIN_NEW_MESSAGES:
            ids.append(conversation.pk)
    return ids


_ = Direction
