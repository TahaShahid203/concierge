"""One staff chat turn: history in, tools, a reply (and any proposed actions) out."""

from __future__ import annotations

import datetime as dt
from typing import Any

import structlog
from django.conf import settings
from django.utils import timezone

from apps.agent import prompts
from apps.agent.domain.enums import ChatRole, ErrorCode, ToolStatus
from apps.agent.llm.base import LLMError
from apps.agent.llm.factory import get_llm
from apps.agent.loop import run_loop
from apps.agent.models import StaffChatMessage
from apps.agent.staff_assistant.context import StaffToolContext
from apps.agent.staff_assistant.tools import STAFF_REGISTRY, staff_specs
from apps.core.domain.timefmt import to_local
from apps.core.models import AgencySettings
from apps.realtime.events import STAFF_GROUP

log = structlog.get_logger()
HISTORY = 16


def _notify(event: str, staff_id: int) -> None:
    from apps.agent.pipeline import publish_now

    publish_now(event, {"staff_id": staff_id}, [STAFF_GROUP])


def run_staff_turn(message_id: int) -> StaffChatMessage:
    user_message = StaffChatMessage.objects.select_related("staff").get(pk=message_id, role=ChatRole.USER)
    staff = user_message.staff
    agency = AgencySettings.load()
    now = timezone.now()
    ctx = StaffToolContext(staff=staff, now=now, timezone=agency.timezone)
    system = prompts.render(
        "staff_assistant",
        agency_name=agency.agency_name,
        staff_name=staff.display_name or staff.name,
        today=f"{to_local(now, agency.timezone):%A %Y-%m-%d}",
        timezone=agency.timezone,
    ).text
    history = list(StaffChatMessage.objects.filter(staff=staff, id__lte=user_message.pk).order_by("-id")[:HISTORY])[
        ::-1
    ]
    messages: list[dict[str, Any]] = [
        {"role": "user" if m.role == ChatRole.USER else "assistant", "content": m.content} for m in history
    ]
    trace: list[dict[str, Any]] = []

    def record(name: str, args: dict[str, Any], result: dict[str, Any], status: ToolStatus, reason: str) -> None:
        trace.append({"tool": name, "status": status.value, "arguments": args, "reason": reason})

    _notify("assistant.status", staff.pk)
    is_error = False
    try:
        loop = run_loop(
            get_llm(),
            ctx,
            system=system,
            user="",
            tool_names=list(STAFF_REGISTRY),
            model=settings.AGENT_MODEL,
            max_calls=8,
            temperature=settings.AGENT["TEMPERATURE"],
            timeout=settings.AGENT["LLM_TIMEOUT_SECONDS"],
            record=record,
            allow_no_intents=True,
            messages=messages,
            registry=STAFF_REGISTRY,
            specs=staff_specs(),
        )
        if loop.final and loop.final.messages:
            reply = "\n\n".join(loop.final.messages)
        elif ctx.proposed:
            reply = "I prepared the actions below. Please check and approve them."
        else:
            reply, is_error = "Sorry, I couldn't put an answer together. Could you rephrase?", True
    except LLMError as exc:
        log.warning("staff_assistant_llm_error", code=exc.code.value)
        reply = "I couldn't reach the AI service just now" + (
            " (rate limited, try again in a minute)."
            if exc.code == ErrorCode.PROVIDER_RATE_LIMIT
            else ". Please try again."
        )
        is_error = True
    answer = StaffChatMessage.objects.create(
        staff=staff, role=ChatRole.ASSISTANT, content=reply, trace=trace, is_error=is_error
    )
    for action in ctx.proposed:
        action.chat_message = answer
        action.save(update_fields=["chat_message"])
    _notify("assistant.message", staff.pk)
    return answer


_ = dt
