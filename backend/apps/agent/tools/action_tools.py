from __future__ import annotations

import datetime as dt
from typing import Any, Literal
from zoneinfo import ZoneInfo

from pydantic import BaseModel, Field

from apps.agent.classifier import ACCEPTS, classify_confirmation
from apps.agent.domain.schemas import DeclareIntentsArgs
from apps.agent.tools.base import Tool, ToolContext, ToolReject, quote_in_texts
from apps.conversations.domain.enums import HandoffCategory
from apps.conversations.domain.handoff_rules import HandoffRejected, validate_parts
from apps.people import services as people
from apps.viewings import services as viewings
from apps.viewings.domain.enums import ViewingType
from apps.viewings.models import Viewing


def _reject(exc: Exception) -> ToolReject:
    return ToolReject(getattr(exc, "code", "REJECTED"), getattr(exc, "message", str(exc)))


class DeclareIntents(Tool):
    name = "declare_intents"
    description = (
        "MUST be your first call every turn. List everything the lead's new messages ask for, once each. "
        "target is the L/R ref when the intent is about one listing or request."
    )
    Args = DeclareIntentsArgs

    def execute(self, ctx: ToolContext, args: DeclareIntentsArgs) -> dict[str, Any]:  # type: ignore[override]
        if ctx.declared:
            raise ToolReject("ALREADY_DECLARED", "Intents were already declared this turn.")
        for decl in args.intents:
            if decl.type not in ctx.allowed_intents:
                raise ToolReject("INTENT_NOT_AVAILABLE", f"{decl.type.value} does not apply right now.")
            if decl.target:
                (ctx.resolve_listing if decl.target[0] in "Ll" else ctx.resolve_request)(decl.target)
        ctx.declared = list(args.intents)
        return {"declared": [d.type.value for d in args.intents]}


class RequestViewingArgs(BaseModel):
    listing: str
    viewing_type: Literal["PRIVATE", "OPEN_HOUSE"]
    open_house: str | None = Field(default=None, description="O ref, required for OPEN_HOUSE")
    preference: str = Field(default="", max_length=200, description="The lead's own words about when")


class RequestViewing(Tool):
    name = "request_viewing"
    description = (
        "Start arranging a viewing. PRIVATE asks the team for times; OPEN_HOUSE needs an O ref from "
        "list_open_houses. Safe to call twice. The system sends the confirmation message itself."
    )
    Args = RequestViewingArgs

    def execute(self, ctx: ToolContext, args: RequestViewingArgs) -> dict[str, Any]:  # type: ignore[override]
        listing = ctx.resolve_listing(args.listing)
        open_house = None
        if args.viewing_type == ViewingType.OPEN_HOUSE:
            if not args.open_house or not args.open_house[1:].isdigit():
                raise ToolReject("OPEN_HOUSE_REQUIRED", "Pass the O ref from list_open_houses.")
            open_house = Viewing.objects.filter(pk=int(args.open_house[1:])).first()
        try:
            request, created = viewings.request_viewing(
                ctx.conversation,
                ctx.lead,
                listing,
                args.viewing_type,
                open_house=open_house,
                preference=args.preference,
            )
        except viewings.ViewingRejected as exc:
            raise _reject(exc) from exc
        return {
            "request": f"R{request.pk}",
            "status": request.status,
            "created": created,
            "next": "The team will suggest times; say you are checking with them."
            if request.status == "AWAITING_STAFF"
            else "The system sends a confirmation to reply YES to.",
        }


class RespondToOfferArgs(BaseModel):
    request: str
    action: Literal["ACCEPT_OFFER", "REJECT_ALL"]
    offer: int | None = Field(default=None, description="1-based number of the time chosen")
    note: str = Field(default="", max_length=200)
    counter_starts_at: str | None = Field(
        default=None, description="ISO local time the lead proposes, e.g. 2026-12-27T11:00"
    )


class RespondToOffer(Tool):
    name = "respond_to_offer"
    description = "Record the lead's choice among times offered by the team, or that none work (with their preference)."
    Args = RespondToOfferArgs

    def execute(self, ctx: ToolContext, args: RespondToOfferArgs) -> dict[str, Any]:  # type: ignore[override]
        request = ctx.resolve_request(args.request)
        try:
            if args.action == "ACCEPT_OFFER":
                if args.offer is None:
                    raise ToolReject("OFFER_REQUIRED", "Pass the number of the chosen time.")
                request = viewings.accept_offer(request, viewings.offer_by_index(request, args.offer))
                return {
                    "request": args.request,
                    "status": request.status,
                    "next": "The system sends a confirmation to reply YES to.",
                }
            counter = None
            if args.counter_starts_at:
                try:
                    counter = dt.datetime.fromisoformat(args.counter_starts_at).replace(tzinfo=ZoneInfo(ctx.timezone))
                except ValueError as exc:
                    raise ToolReject("INVALID_TIME", "counter_starts_at must look like 2026-12-27T11:00.") from exc
            request = viewings.reject_offers(request, args.note, counter)
            return {"request": args.request, "status": request.status, "next": "The team will suggest new times."}
        except viewings.ViewingRejected as exc:
            raise _reject(exc) from exc


class AnswerConfirmationArgs(BaseModel):
    request: str | None = Field(default=None, description="R ref when more than one confirmation is pending")


class AnswerConfirmation(Tool):
    name = "answer_confirmation"
    description = (
        "Call when the lead replies to a pending confirmation. You do not supply the decision: the system "
        "judges the lead's actual words. If it is not a clear yes you will be told to ask again."
    )
    Args = AnswerConfirmationArgs

    def execute(self, ctx: ToolContext, args: AnswerConfirmationArgs) -> dict[str, Any]:  # type: ignore[override]
        pending = viewings.pending_confirmations(ctx.conversation)
        if args.request:
            request = ctx.resolve_request(args.request)
            if request not in pending:
                raise ToolReject("NOT_PENDING", f"{args.request} has no pending confirmation.")
        elif len(pending) == 1:
            request = pending[0]
        elif not pending:
            raise ToolReject("NOT_PENDING", "There is no pending confirmation.")
        else:
            raise ToolReject(
                "AMBIGUOUS_TARGET", "More than one confirmation is pending: ask the lead which one, or pass request."
            )
        for name, call_args in ctx.ok_calls:
            if name in {"respond_to_offer", "cancel_viewing"} and call_args.get("request") == f"R{request.pk}":
                raise ToolReject(
                    "CONFLICTING_INTENT",
                    "The same message also changes this request; ask the lead to confirm separately.",
                )
        if request.booking_id:
            return {"booked": True, "request": f"R{request.pk}", "already": True}
        lead_message = ctx.batch_texts[-1] if ctx.batch_texts else ""
        result = classify_confirmation(ctx.classifier, viewings.confirmation_text(request), lead_message)
        if result.decision != ACCEPTS or not quote_in_texts(result.quote, ctx.batch_texts):
            raise ToolReject(
                "NOT_AN_ACCEPTANCE",
                "That was not a clear yes. Ask: 'Shall I confirm it? Reply YES or tell me what to change.'",
            )
        try:
            viewings.book(request)
        except viewings.ViewingRejected as exc:
            raise _reject(exc) from exc
        return {
            "booked": True,
            "request": f"R{request.pk}",
            "note": "The system sends the booking confirmation itself.",
        }


class CancelViewingArgs(BaseModel):
    request: str
    reason: str = Field(default="", max_length=200)


class CancelViewing(Tool):
    name = "cancel_viewing"
    description = "Cancel the lead's own viewing request or booking. Staff are alerted. Safe to call twice."
    Args = CancelViewingArgs

    def execute(self, ctx: ToolContext, args: CancelViewingArgs) -> dict[str, Any]:  # type: ignore[override]
        request = ctx.resolve_request(args.request)
        try:
            request = viewings.cancel_request(request, args.reason)
        except viewings.ViewingRejected as exc:
            raise _reject(exc) from exc
        return {"request": args.request, "status": request.status}


class UpdateLeadArgs(BaseModel):
    evidence: str = Field(description="An exact quote from the lead's messages supporting these values")
    name: str | None = None
    email: str | None = None
    budget_min: int | None = Field(default=None, description="Whole currency units")
    budget_max: int | None = Field(default=None, description="Whole currency units")
    bedrooms_min: int | None = None
    areas: list[str] | None = Field(default=None, description="Area slugs")
    timeline: Literal["ASAP", "ONE_TO_THREE_MONTHS", "THREE_TO_SIX_MONTHS", "BROWSING"] | None = None
    declined: list[Literal["name", "budget_max", "bedrooms_min", "areas_wanted", "timeline"]] = Field(
        default_factory=list
    )


class UpdateLead(Tool):
    name = "update_lead"
    description = "Save facts the lead stated. Requires an exact quote as evidence. Never guess a value."
    Args = UpdateLeadArgs

    def execute(self, ctx: ToolContext, args: UpdateLeadArgs) -> dict[str, Any]:  # type: ignore[override]
        if not quote_in_texts(args.evidence, ctx.lead_texts):
            raise ToolReject("EVIDENCE_NOT_FOUND", "The evidence must be an exact quote from the lead's own messages.")
        try:
            outcome = people.apply_lead_update(
                ctx.lead,
                name=args.name,
                email=args.email,
                budget_min=args.budget_min,
                budget_max=args.budget_max,
                bedrooms_min=args.bedrooms_min,
                areas=args.areas,
                timeline=args.timeline,
                declined=[str(d) for d in args.declined] or None,
            )
        except people.LeadUpdateRejected as exc:
            raise _reject(exc) from exc
        ctx.lead.refresh_from_db()
        ctx.lead_facts_changed = bool(outcome["updated"])
        return {**outcome, "qualification": ctx.lead.qualification, "still_missing": people.still_missing(ctx.lead)}


class HandoffArgs(BaseModel):
    category: Literal[
        "LEAD_REQUESTED_HUMAN",
        "COMPLAINT",
        "PRICE_NEGOTIATION",
        "QUESTION_OUTSIDE_SCOPE",
        "ACCESS_PROBLEM",
        "CONTACT_PREFERENCE",
    ]
    lead_wants: str = Field(description="Specifically what the lead wants")
    already_done: str = Field(description="What you already did or told them")
    human_must_do: str = Field(description="What the human must do next")


class HandoffToHuman(Tool):
    name = "handoff_to_human"
    description = (
        "Pass the conversation to the team. Answer what you can first. Be specific in all three fields; "
        "generic text is rejected. The system writes the handoff line to the lead."
    )
    Args = HandoffArgs

    def execute(self, ctx: ToolContext, args: HandoffArgs) -> dict[str, Any]:  # type: ignore[override]
        parts = (args.lead_wants, args.already_done, args.human_must_do)
        try:
            validate_parts(*parts)
        except HandoffRejected as exc:
            ctx.handoff_rejections += 1
            if ctx.handoff_rejections < 2:
                raise ToolReject("SUMMARY_TOO_GENERIC", str(exc)) from exc
            # A handoff must never fail because of its summary: write it from facts.
            quoted = (ctx.batch_texts[-1] if ctx.batch_texts else "")[:150]
            parts = (
                f'The lead wrote: "{quoted}"',
                "The bot could not produce a specific summary after two attempts.",
                "Read the conversation and reply to the lead directly.",
            )
        ctx.pending_handoff = {
            "category": HandoffCategory(args.category),
            "lead_wants": parts[0],
            "already_done": parts[1],
            "human_must_do": parts[2],
        }
        return {"handoff": "staged", "note": "Now reply with what you could answer; the system adds the handoff line."}


class SendQualificationFormArgs(BaseModel):
    pass


class SendQualificationForm(Tool):
    name = "send_qualification_form"
    description = "Offer the short preferences form instead of asking several questions. Say a friendly line about it in your reply."
    Args = SendQualificationFormArgs

    def execute(self, ctx: ToolContext, args: SendQualificationFormArgs) -> dict[str, Any]:  # type: ignore[override]
        if not ctx.form_eligible or ctx.lead.form_sent_at:
            raise ToolReject(
                "FORM_NOT_AVAILABLE", "The form was already sent or does not apply. Ask one question instead."
            )
        ctx.pending_form = True
        return {"form": "will be attached after your reply"}


ACTION_TOOLS: list[type[Tool]] = [
    DeclareIntents,
    RequestViewing,
    RespondToOffer,
    AnswerConfirmation,
    CancelViewing,
    UpdateLead,
    HandoffToHuman,
    SendQualificationForm,
]
