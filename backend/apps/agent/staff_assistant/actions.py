"""Executing a proposed action, as the staff member who approved it. State is re-checked at execution time
because it may have changed since the proposal."""

from __future__ import annotations

import datetime as dt
from typing import Any
from zoneinfo import ZoneInfo

from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.agent.domain.enums import ActionKind, ActionStatus
from apps.agent.models import ProposedAction
from apps.catalog.models import Chunk, Listing
from apps.catalog.services import index_listing
from apps.conversations import services as conv
from apps.conversations.models import Conversation
from apps.core.models import AgencySettings
from apps.core.services import write_audit
from apps.realtime.events import publish
from apps.viewings import services as viewings
from apps.viewings.models import Viewing, ViewingRequest


class ActionFailed(Exception):
    pass


def _local(text: str) -> dt.datetime:
    return dt.datetime.fromisoformat(text).replace(tzinfo=ZoneInfo(AgencySettings.load().timezone))


def _run(action: ProposedAction, staff: Any) -> str:
    p: dict[str, Any] = action.payload
    kind = ActionKind(action.kind)
    if kind == ActionKind.OFFER_TIMES:
        request = ViewingRequest.objects.get(pk=p["request"])
        starts = [_local(t) for t in p["times"]]
        try:
            viewings.offer_times(request, staff, [(s, s + dt.timedelta(minutes=30)) for s in starts])
        except viewings.ViewingRejected as exc:
            raise ActionFailed(exc.message) from exc
        return "Times sent to the lead."
    if kind == ActionKind.CREATE_OPEN_HOUSE:
        listing = Listing.objects.get(pk=p["listing"])
        start = _local(p["starts_at"])
        end = start + dt.timedelta(minutes=p["duration_minutes"])
        for host in (staff, None):
            try:
                with transaction.atomic():
                    viewing = Viewing.objects.create(
                        listing=listing,
                        viewing_type="OPEN_HOUSE",
                        starts_at=start,
                        ends_at=end,
                        capacity=p["capacity"],
                        host=host,
                    )
                publish("viewing_request.updated", {"viewing_id": viewing.pk})
                return "Open house created." + ("" if host else " (You were busy then, so it has no host.)")
            except IntegrityError:
                continue
        raise ActionFailed("That time now overlaps another viewing at this listing.")
    conversation = Conversation.objects.get(pk=p["conversation"]) if "conversation" in p else None
    if kind == ActionKind.SEND_MESSAGE:
        assert conversation is not None
        try:
            conv.staff_send(conversation, staff, p["text"])
        except ValueError as exc:
            raise ActionFailed(str(exc)) from exc
        return "Message queued for WhatsApp."
    if kind == ActionKind.ADD_NOTE:
        assert conversation is not None
        try:
            conv.create_instruction(conversation, staff, p["text"])
        except ValueError as exc:
            raise ActionFailed(str(exc)) from exc
        return "Note added for the assistant."
    if kind == ActionKind.TAKE_OVER:
        assert conversation is not None
        try:
            conv.take_over(conversation, staff)
        except ValueError as exc:
            raise ActionFailed(str(exc)) from exc
        return "You have taken over."
    if kind == ActionKind.HAND_BACK:
        assert conversation is not None
        conv.hand_back(conversation, staff, "Handed back via the assistant.")
        return "Handed back to the assistant."
    if kind == ActionKind.CLOSE_CONVERSATION:
        assert conversation is not None
        conv.close_conversation(conversation, staff)
        return "Conversation closed."
    if kind == ActionKind.CANCEL_VIEWING:
        try:
            viewings.cancel_request(ViewingRequest.objects.get(pk=p["request"]), "cancelled via the assistant")
        except viewings.ViewingRejected as exc:
            raise ActionFailed(exc.message) from exc
        return "Viewing cancelled."
    if kind == ActionKind.SET_LISTING_STATUS:
        listing = Listing.objects.get(pk=p["listing"])
        listing.status = p["status"]
        listing.save(update_fields=["status", "updated_at"])
        if p["status"] == "SOLD":
            Chunk.objects.filter(listing=listing).delete()
        else:
            index_listing(listing)
        return "Listing updated."
    raise ActionFailed(f"Unknown action {action.kind}")


def approve(action: ProposedAction, staff: Any) -> ProposedAction:
    if action.status != ActionStatus.PENDING or action.staff_id != staff.pk:
        raise ActionFailed("This action is no longer pending.")
    try:
        with transaction.atomic():
            action.result = _run(action, staff)
            action.status = ActionStatus.APPROVED
    except ActionFailed as exc:
        action.result, action.status = str(exc), ActionStatus.FAILED
    except Exception as exc:  # state changed under us (row deleted, etc.)
        action.result, action.status = f"Could not do it: {exc.__class__.__name__}", ActionStatus.FAILED
    action.resolved_at = timezone.now()
    action.save()
    write_audit(
        staff,
        "UPDATE",
        "ProposedAction",
        action.pk,
        {"via": "assistant", "kind": action.kind, "status": action.status, "summary": action.summary[:200]},
    )
    return action


def dismiss(action: ProposedAction, staff: Any) -> ProposedAction:
    if action.status != ActionStatus.PENDING or action.staff_id != staff.pk:
        raise ActionFailed("This action is no longer pending.")
    action.status, action.resolved_at = ActionStatus.DISMISSED, timezone.now()
    action.save()
    return action
