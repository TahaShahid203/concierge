"""Tools that create viewing slots. They exist ONLY while a staff instruction is active, and every call
must be backed by an instruction that names the exact day and time. Staff are accountable: the instruction's
author becomes the host/offerer and the audit trail records that the agent acted on their behalf."""

from __future__ import annotations

import datetime as dt
from typing import Any
from zoneinfo import ZoneInfo

from django.db import IntegrityError, transaction
from django.utils import timezone
from pydantic import BaseModel, Field

from apps.agent.domain.instruction_auth import instruction_supports
from apps.agent.tools.base import Tool, ToolContext, ToolReject
from apps.core.domain.timefmt import format_range
from apps.core.services import write_audit
from apps.viewings import services as viewings
from apps.viewings.models import Viewing

MAX_DAYS_AHEAD = 90


def _parse(ctx: ToolContext, text: str) -> dt.datetime:
    try:
        start = dt.datetime.fromisoformat(text).replace(tzinfo=ZoneInfo(ctx.timezone))
    except ValueError as exc:
        raise ToolReject("INVALID_TIME", "starts_at must look like 2026-12-30T14:00 (local time).") from exc
    if start <= timezone.now() or start > timezone.now() + dt.timedelta(days=MAX_DAYS_AHEAD):
        raise ToolReject("INVALID_TIME", f"The time must be in the future and within {MAX_DAYS_AHEAD} days.")
    return start


def _authorise(ctx: ToolContext, start: dt.datetime) -> Any:
    for instruction in sorted(ctx.instructions, key=lambda i: -i.pk):
        if instruction_supports(instruction.text, start.astimezone(ZoneInfo(ctx.timezone))):
            return instruction
    raise ToolReject(
        "NOT_AUTHORISED",
        "No active staff instruction names that exact day and time. Do not schedule it; tell the lead the team will confirm.",
    )


class CreateOpenHouseArgs(BaseModel):
    listing: str
    starts_at: str = Field(description="Local time, e.g. 2026-12-30T14:00")
    duration_minutes: int = Field(default=120, ge=30, le=360)
    capacity: int = Field(default=10, ge=1, le=100)


class CreateOpenHouse(Tool):
    name = "create_open_house"
    description = (
        "Create an open house at a listing. ONLY when an active staff instruction names the exact day and time; "
        "never because a lead asked. Afterwards call request_viewing with viewing_type OPEN_HOUSE and the returned O ref."
    )
    Args = CreateOpenHouseArgs

    def execute(self, ctx: ToolContext, args: CreateOpenHouseArgs) -> dict[str, Any]:  # type: ignore[override]
        listing = ctx.resolve_listing(args.listing)
        start = _parse(ctx, args.starts_at)
        instruction = _authorise(ctx, start)
        end = start + dt.timedelta(minutes=args.duration_minutes)
        existing = Viewing.objects.filter(
            listing=listing, viewing_type="OPEN_HOUSE", starts_at=start, status="SCHEDULED"
        ).first()
        if existing:  # idempotent: a retried turn must not create a duplicate
            return {
                "open_house": f"O{existing.pk}",
                "time": format_range(existing.starts_at, existing.ends_at, ctx.timezone),
                "already": True,
            }
        viewing = None
        for host in (instruction.staff, None):  # if the author is busy then, still create it, just without a host
            try:
                with transaction.atomic():
                    viewing = Viewing.objects.create(
                        listing=listing,
                        viewing_type="OPEN_HOUSE",
                        starts_at=start,
                        ends_at=end,
                        capacity=args.capacity,
                        host=host,
                    )
                break
            except IntegrityError:
                continue
        if viewing is None:
            raise ToolReject("TIME_CONFLICT", "Another viewing already occupies that time at this listing.")
        write_audit(instruction.staff, "CREATE", "Viewing", viewing.pk, {"via": "agent", "instruction": instruction.pk})
        return {
            "open_house": f"O{viewing.pk}",
            "time": format_range(start, end, ctx.timezone),
            "spots": args.capacity,
            "next": "Now call request_viewing with viewing_type OPEN_HOUSE and this O ref so the lead gets a confirmation.",
        }


class OfferViewingTimeArgs(BaseModel):
    request: str = Field(description="R ref of the lead's viewing request that is waiting for times")
    starts_at: str = Field(description="Local time, e.g. 2026-12-30T14:00")


class OfferViewingTime(Tool):
    name = "offer_viewing_time"
    description = (
        "Offer one 30-minute private viewing time for a request that is waiting for staff. ONLY when an active staff "
        "instruction names the exact day and time. The system messages the lead the offer itself."
    )
    Args = OfferViewingTimeArgs

    def execute(self, ctx: ToolContext, args: OfferViewingTimeArgs) -> dict[str, Any]:  # type: ignore[override]
        request = ctx.resolve_request(args.request)
        start = _parse(ctx, args.starts_at)
        instruction = _authorise(ctx, start)
        if request.status == "OFFERS_SENT" and request.offers.filter(starts_at=start).exists():
            return {"offered": format_range(start, start + dt.timedelta(minutes=30), ctx.timezone), "already": True}
        try:
            viewings.offer_times(request, instruction.staff, [(start, start + dt.timedelta(minutes=30))])
        except viewings.ViewingRejected as exc:
            raise ToolReject(exc.code, exc.message) from exc
        write_audit(
            instruction.staff, "UPDATE", "ViewingRequest", request.pk, {"via": "agent", "offered": args.starts_at}
        )
        return {
            "offered": format_range(start, start + dt.timedelta(minutes=30), ctx.timezone),
            "note": "The system already sent the lead this time. Do not list it again; just add a short friendly line.",
        }


STAFF_TOOLS: list[type[Tool]] = [CreateOpenHouse, OfferViewingTime]
