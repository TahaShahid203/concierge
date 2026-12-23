from __future__ import annotations

import datetime as dt
import json
import time
import uuid
from typing import Any

import httpx
from django.conf import settings
from django.contrib.auth import authenticate, login, logout
from django.db import IntegrityError, transaction
from django.db.models import Avg, Count, Exists, OuterRef, Q, Sum
from django.middleware.csrf import get_token
from django.utils import timezone
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action, api_view, authentication_classes, permission_classes, throttle_classes
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle

from apps.agent.models import AgentRun, ProposedAction, StaffChatMessage
from apps.api import serializers as s
from apps.catalog import geocode as geocoding
from apps.catalog import services as catalog
from apps.catalog.models import Area, Document, Listing
from apps.conversations import services as conv
from apps.conversations.domain.enums import ConversationStatus
from apps.conversations.models import Conversation, Handoff, Message
from apps.core import removal
from apps.core.models import AgencySettings, AuditEntry
from apps.core.services import write_audit
from apps.ingest.domain.signature import simulator_signature
from apps.ingest.models import InboundEvent
from apps.people import services as people
from apps.people.models import Lead, Staff
from apps.viewings import services as viewings
from apps.viewings.models import Viewing, ViewingRequest

# --- auth ------------------------------------------------------------------------------------


@api_view(["GET"])
@permission_classes([AllowAny])
def csrf(request: Request) -> Response:
    return Response({"csrfToken": get_token(request._request)})


@api_view(["POST"])
@permission_classes([AllowAny])
@throttle_classes([ScopedRateThrottle])
def login_view(request: Request) -> Response:
    user = authenticate(
        request._request, username=request.data.get("email", ""), password=request.data.get("password", "")
    )
    if user is None:
        return Response({"detail": "Wrong email or password."}, status=status.HTTP_400_BAD_REQUEST)
    login(request._request, user)
    return Response(s.StaffSerializer(user).data)


login_view.cls.throttle_scope = "login"  # type: ignore[attr-defined]


@api_view(["POST"])
def logout_view(request: Request) -> Response:
    logout(request._request)
    return Response(status=status.HTTP_204_NO_CONTENT)


@api_view(["GET"])
def me(request: Request) -> Response:
    return Response(s.StaffSerializer(request.user).data)


@api_view(["GET"])
def geocode(request: Request) -> Response:
    """?q=address text, or ?lat=&lng= for a dropped pin. Used by the listing form's map."""
    try:
        if q := request.query_params.get("q", "").strip():
            return Response(geocoding.search(q))
        lat, lng = request.query_params.get("lat"), request.query_params.get("lng")
        if lat and lng:
            place = geocoding.reverse(float(lat), float(lng))
            return Response([place] if place else [])
    except ValueError as exc:
        raise ValidationError("lat and lng must be numbers.") from exc
    except geocoding.GeocodeError as exc:
        return Response({"detail": str(exc)}, status=status.HTTP_503_SERVICE_UNAVAILABLE)
    raise ValidationError("Give q (an address) or lat and lng.")


def _notify(request: Request) -> bool:
    """Deletes tell the affected people by default; the confirmation dialog sends notify=0 when staff untick it."""
    return request.query_params.get("notify", "1") != "0"


# --- conversations -----------------------------------------------------------------------------


class ConversationViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    serializer_class = s.ConversationListSerializer

    def get_queryset(self):  # type: ignore[no-untyped-def]
        open_handoff = Handoff.objects.filter(conversation=OuterRef("pk"), resolved_at__isnull=True)
        qs = Conversation.objects.select_related("lead", "assigned_to").annotate(
            urgent=Exists(open_handoff.filter(priority="URGENT"))
        )
        if self.action != "list":
            return qs  # a closed chat must stay reachable by id (the Closed tab, a deleted lead's chat)
        queue = self.request.query_params.get("queue", "all")
        user = self.request.user
        if queue == "needs_you":
            waiting = ViewingRequest.objects.filter(conversation=OuterRef("pk"), status="AWAITING_STAFF")
            qs = qs.filter(Q(status=ConversationStatus.AWAITING_HUMAN) | Exists(waiting))
        elif queue == "needs_human":
            qs = qs.filter(status=ConversationStatus.AWAITING_HUMAN)
        elif queue == "needs_input":
            qs = qs.filter(Exists(ViewingRequest.objects.filter(conversation=OuterRef("pk"), status="AWAITING_STAFF")))
        elif queue == "mine":
            qs = qs.filter(assigned_to=user).exclude(status=ConversationStatus.CLOSED)
        elif queue == "closed":
            qs = qs.filter(status=ConversationStatus.CLOSED)
        else:
            qs = qs.exclude(status=ConversationStatus.CLOSED)
        term = self.request.query_params.get("q", "").strip()
        if term:
            qs = qs.filter(Q(lead__name__icontains=term) | Q(lead__phone_number__icontains=term))
        return qs.order_by("-urgent", "-last_message_at", "-id")

    def retrieve(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        conversation = self.get_object()
        return Response(self._detail(conversation))

    def _detail(self, conversation: Conversation) -> dict[str, Any]:
        handoff = conv.open_handoff(conversation)
        summary = conv.latest_summary(conversation)
        return {
            **s.ConversationListSerializer(conversation).data,
            "lead_detail": s.LeadSerializer(conversation.lead).data,
            "shortlist": s.ShortlistSerializer(conv.shortlist(conversation), many=True).data,
            "viewing_requests": s.ViewingRequestSerializer(
                ViewingRequest.objects.filter(conversation=conversation)
                .select_related("listing", "lead", "booking__viewing")
                .prefetch_related("offers"),
                many=True,
            ).data,
            "handoff": s.HandoffSerializer(handoff).data if handoff else None,
            "summary": s.SummarySerializer(summary).data if summary else None,
            "instructions": s.InstructionSerializer(conversation.instructions.order_by("-id")[:20], many=True).data,
            "missing_fields": people.still_missing(conversation.lead),
            "opted_out": conversation.lead.is_opted_out,
        }

    @action(detail=True, methods=["get"])
    def messages(self, request: Request, pk: str | None = None) -> Response:
        qs = (
            Message.objects.filter(conversation=self.get_object())
            .select_related("produced_by_run")
            .order_by("created_at", "id")
        )
        return Response(s.MessageSerializer(qs, many=True).data)

    @action(detail=True, methods=["post"])
    def take_over(self, request: Request, pk: str | None = None) -> Response:
        try:
            conversation = conv.take_over(self.get_object(), request.user)
        except ValueError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_409_CONFLICT)
        return Response(self._detail(conversation))

    @action(detail=True, methods=["post"])
    def hand_back(self, request: Request, pk: str | None = None) -> Response:
        conversation = self.get_object()
        if conversation.status != ConversationStatus.HUMAN_ACTIVE:
            return Response({"detail": "Take over first, then hand back."}, status=status.HTTP_409_CONFLICT)
        return Response(self._detail(conv.hand_back(conversation, request.user, request.data.get("note", ""))))

    @action(detail=False, methods=["post"])
    def start(self, request: Request) -> Response:
        """Message a new or existing number first. A new number becomes a lead; the assistant takes it from there."""
        try:
            conversation, lead, assistant_opens = conv.start_outreach(
                request.user,
                str(request.data.get("phone", "")),
                name=str(request.data.get("name", "")).strip(),
                message=str(request.data.get("message", "")),
            )
        except ValueError as exc:
            raise ValidationError(str(exc)) from exc
        if assistant_opens:
            from apps.agent.tasks import run_turn

            transaction.on_commit(lambda: run_turn.delay(conversation.pk, "STAFF_INSTRUCTION"))
        return Response({"conversation_id": conversation.pk, "lead_id": lead.pk}, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"])
    def close(self, request: Request, pk: str | None = None) -> Response:
        return Response(self._detail(conv.close_conversation(self.get_object(), request.user)))

    @action(detail=True, methods=["post"])
    def read(self, request: Request, pk: str | None = None) -> Response:
        conv.mark_read(self.get_object())
        return Response(status=status.HTTP_204_NO_CONTENT)

    @action(detail=True, methods=["post"])
    def reply(self, request: Request, pk: str | None = None) -> Response:
        """Staff message to the lead. A leading '@agent' is routed to an INTERNAL instruction instead, server-side."""
        conversation = self.get_object()
        text = str(request.data.get("text", "")).strip()
        if not text:
            raise ValidationError("Write a message first.")
        if text.lower().startswith("@agent"):
            return self._instruct(conversation, request, text[6:].strip())
        try:
            message = conv.staff_send(conversation, request.user, text)
        except ValueError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_409_CONFLICT)
        return Response(s.MessageSerializer(message).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"])
    def instructions(self, request: Request, pk: str | None = None) -> Response:
        return self._instruct(self.get_object(), request, str(request.data.get("text", "")).strip())

    def _instruct(self, conversation: Conversation, request: Request, text: str) -> Response:
        grants = list(Listing.objects.filter(pk__in=request.data.get("grant_secret_for", [])))
        try:
            instruction = conv.create_instruction(conversation, request.user, text, grant_secret_for=grants)
        except ValueError as exc:
            raise ValidationError(str(exc)) from exc
        if request.data.get("respond_now") and conversation.status == ConversationStatus.BOT_ACTIVE:
            from apps.agent.tasks import run_turn

            transaction.on_commit(lambda: run_turn.delay(conversation.pk, "STAFF_INSTRUCTION"))
        return Response(s.InstructionSerializer(instruction).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"], url_path=r"instructions/(?P<instruction_id>\d+)/revoke")
    def revoke_instruction(self, request: Request, pk: str | None = None, instruction_id: str = "") -> Response:
        instruction = self.get_object().instructions.get(pk=instruction_id)
        return Response(s.InstructionSerializer(conv.revoke_instruction(instruction, request.user)).data)

    @action(detail=True, methods=["put"])
    def summary(self, request: Request, pk: str | None = None) -> Response:
        text = str(request.data.get("text", "")).strip()
        if not text:
            raise ValidationError("Summary cannot be empty.")
        row = conv.add_summary(self.get_object(), text, None, source="STAFF_EDIT", staff=request.user)
        return Response(s.SummarySerializer(row).data)

    @action(detail=True, methods=["post"])
    def respond_now(self, request: Request, pk: str | None = None) -> Response:
        from apps.agent.tasks import run_turn

        conversation = self.get_object()
        transaction.on_commit(lambda: run_turn.delay(conversation.pk, "STAFF_INSTRUCTION"))
        return Response(status=status.HTTP_202_ACCEPTED)


# --- viewings ----------------------------------------------------------------------------------


class ViewingRequestViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    serializer_class = s.ViewingRequestSerializer

    def get_queryset(self):  # type: ignore[no-untyped-def]
        qs = (
            ViewingRequest.objects.select_related("listing", "lead", "booking__viewing")
            .prefetch_related("offers")
            .order_by("staff_due_at", "-id")
        )
        if st := self.request.query_params.get("status"):
            qs = qs.filter(status=st)
        return qs

    @action(detail=True, methods=["post"])
    def offer(self, request: Request, pk: str | None = None) -> Response:
        slots = self._slots(request)
        try:
            result = viewings.offer_times(self.get_object(), request.user, slots)
        except viewings.ViewingRejected as exc:
            return Response({"code": exc.code, "detail": exc.message}, status=status.HTTP_409_CONFLICT)
        return Response(s.ViewingRequestSerializer(result).data)

    @action(detail=True, methods=["post"])
    def conflicts(self, request: Request, pk: str | None = None) -> Response:
        """Live warnings for the offer form (listing overlaps and the host's other viewings)."""
        obj = self.get_object()
        out = [viewings.find_conflicts(obj.listing, a, b, host=request.user) for a, b in self._slots(request)]
        return Response({"conflicts": out})

    @action(detail=True, methods=["post"])
    def cancel(self, request: Request, pk: str | None = None) -> Response:
        try:
            result = viewings.cancel_request(self.get_object(), request.data.get("reason", "staff"))
        except viewings.ViewingRejected as exc:
            return Response({"code": exc.code, "detail": exc.message}, status=status.HTTP_409_CONFLICT)
        return Response(s.ViewingRequestSerializer(result).data)

    def _slots(self, request: Request) -> list[tuple[dt.datetime, dt.datetime]]:
        try:
            return [
                (dt.datetime.fromisoformat(x["starts_at"]), dt.datetime.fromisoformat(x["ends_at"]))
                for x in request.data.get("slots", [])
            ]
        except (KeyError, ValueError, TypeError) as exc:
            raise ValidationError("Each slot needs ISO starts_at and ends_at.") from exc


# --- generic audited CRUD ----------------------------------------------------------------------


class AuditedViewSet(viewsets.ModelViewSet):
    """Every UI create/update/delete is audited. Deletes go through service functions (soft delete + cascade)."""

    model_name = ""

    def perform_create(self, serializer: Any) -> None:
        obj = serializer.save()
        write_audit(self.request.user, "CREATE", self.model_name, obj.pk, {})

    def perform_update(self, serializer: Any) -> None:
        before = {f: getattr(serializer.instance, f, None) for f in serializer.validated_data if f != "password"}
        obj = serializer.save()
        changes = {
            f: [str(before[f]), str(getattr(obj, f, None))]
            for f in before
            if str(before[f]) != str(getattr(obj, f, None))
        }
        write_audit(self.request.user, "UPDATE", self.model_name, obj.pk, changes)

    def perform_destroy(self, instance: Any) -> None:
        instance.mark_deleted()
        write_audit(self.request.user, "DELETE", self.model_name, instance.pk, {})


class LeadViewSet(AuditedViewSet):
    serializer_class = s.LeadSerializer
    model_name = "Lead"

    def get_queryset(self):  # type: ignore[no-untyped-def]
        qs = Lead.objects.all().order_by("-id")
        if term := self.request.query_params.get("q"):
            qs = qs.filter(Q(name__icontains=term) | Q(phone_number__icontains=term))
        return qs

    def destroy(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        return Response(people.soft_delete_lead(self.get_object(), request.user, notify=_notify(request)))

    @action(detail=True, methods=["get"], url_path="delete-impact")
    def delete_impact(self, request: Request, pk: str | None = None) -> Response:
        return Response(people.lead_delete_impact(self.get_object()))

    @action(detail=True, methods=["post"], url_path="do-not-message")
    def do_not_message(self, request: Request, pk: str | None = None) -> Response:
        lead = self.get_object()
        blocked = bool(request.data.get("blocked", True))
        people.set_do_not_message(lead, request.user, blocked, str(request.data.get("reason", "")))
        return Response({"is_opted_out": lead.is_opted_out})

    @action(detail=True, methods=["post"])
    def forget(self, request: Request, pk: str | None = None) -> Response:
        people.forget_lead(self.get_object(), request.user)
        return Response(status=status.HTTP_204_NO_CONTENT)


class ListingViewSet(AuditedViewSet):
    serializer_class = s.ListingSerializer
    model_name = "Listing"

    def get_queryset(self):  # type: ignore[no-untyped-def]
        qs = Listing.objects.select_related("area").order_by("ref")
        if term := self.request.query_params.get("q"):
            qs = qs.filter(Q(title__icontains=term) | Q(ref__icontains=term) | Q(address_line__icontains=term))
        return qs

    def perform_create(self, serializer: Any) -> None:
        super().perform_create(serializer)
        catalog.index_listing(serializer.instance)

    def perform_update(self, serializer: Any) -> None:
        super().perform_update(serializer)
        catalog.index_listing(serializer.instance)

    def destroy(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        return Response(catalog.soft_delete_listing(self.get_object(), request.user, notify=_notify(request)))

    @action(detail=True, methods=["get"], url_path="delete-impact")
    def delete_impact(self, request: Request, pk: str | None = None) -> Response:
        return Response(catalog.listing_delete_impact(self.get_object()))


class AreaViewSet(AuditedViewSet):
    serializer_class = s.AreaSerializer
    queryset = Area.objects.order_by("name")
    model_name = "Area"

    def perform_destroy(self, instance: Area) -> None:
        if instance.listings.exists():
            raise ValidationError("Move or remove this area's listings first.")
        super().perform_destroy(instance)


class DocumentViewSet(AuditedViewSet):
    serializer_class = s.DocumentSerializer
    queryset = Document.objects.order_by("title")
    model_name = "Document"

    def perform_create(self, serializer: Any) -> None:
        super().perform_create(serializer)
        catalog.index_document(serializer.instance)

    def perform_update(self, serializer: Any) -> None:
        super().perform_update(serializer)
        catalog.index_document(serializer.instance)

    def perform_destroy(self, instance: Document) -> None:
        catalog.soft_delete_document(instance, self.request.user)

    @action(detail=False, methods=["post"])
    def reindex(self, request: Request) -> Response:
        total = sum(catalog.index_document(d) for d in Document.objects.all())
        total += sum(catalog.index_listing(x) for x in Listing.objects.exclude(status="SOLD").select_related("area"))
        return Response({"chunks": total})


class StaffViewSet(AuditedViewSet):
    serializer_class = s.StaffSerializer
    queryset = Staff.objects.order_by("name")
    model_name = "Staff"

    def destroy(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        try:
            return Response(removal.remove_staff(self.get_object(), request.user))
        except ValueError as exc:
            raise ValidationError(str(exc)) from exc

    @action(detail=True, methods=["get"], url_path="delete-impact")
    def delete_impact(self, request: Request, pk: str | None = None) -> Response:
        return Response(removal.plan_staff(self.get_object()).payload())


class ViewingViewSet(AuditedViewSet):
    """Open houses are created here. Private viewings are created by the negotiation, not by hand."""

    serializer_class = s.ViewingSerializer
    model_name = "Viewing"

    def get_queryset(self):  # type: ignore[no-untyped-def]
        qs = Viewing.objects.select_related("listing", "host").order_by("starts_at")
        if self.request.query_params.get("upcoming"):
            qs = qs.filter(starts_at__gte=timezone.now() - dt.timedelta(hours=1), status="SCHEDULED")
        if listing := self.request.query_params.get("listing"):
            qs = qs.filter(listing_id=listing)
        return qs

    def create(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        request.data["viewing_type"] = "OPEN_HOUSE"
        try:
            with transaction.atomic():
                return super().create(request, *args, **kwargs)
        except IntegrityError as exc:
            return (
                Response(
                    {"detail": "That time overlaps another viewing at this listing or for this host."},
                    status=status.HTTP_409_CONFLICT,
                )
                if "overlap" in str(exc) or "no_overlap" in str(exc)
                else Response({"detail": str(exc)[:200]}, status=status.HTTP_400_BAD_REQUEST)
            )

    def destroy(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        return Response(removal.cancel_viewing(self.get_object(), request.user, notify=_notify(request)))

    @action(detail=True, methods=["get"], url_path="delete-impact")
    def delete_impact(self, request: Request, pk: str | None = None) -> Response:
        return Response(removal.plan_viewing(self.get_object()).payload())


class HandoffViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    serializer_class = s.HandoffSerializer

    def get_queryset(self):  # type: ignore[no-untyped-def]
        qs = Handoff.objects.order_by("-id")
        if self.request.query_params.get("open"):
            qs = qs.filter(resolved_at__isnull=True)
        return qs


class AgentRunViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    serializer_class = s.AgentRunSerializer

    def get_queryset(self):  # type: ignore[no-untyped-def]
        qs = AgentRun.objects.order_by("-id")
        if self.request.query_params.get("failed"):
            qs = qs.filter(outcome__in=["ERROR", "BLOCKED_BY_CHECK"])
        return qs

    def retrieve(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        return Response(s.trace_for(self.get_object()) | s.AgentRunSerializer(self.get_object()).data)


class InboundEventViewSet(mixins.ListModelMixin, viewsets.GenericViewSet):
    serializer_class = s.InboundEventSerializer

    def get_queryset(self):  # type: ignore[no-untyped-def]
        qs = InboundEvent.objects.order_by("-id")
        if st := self.request.query_params.get("status"):
            qs = qs.filter(status=st)
        return qs

    @action(detail=False, methods=["post"])
    def replay(self, request: Request) -> Response:
        from apps.ingest.tasks import replay_dead

        return Response({"replayed": replay_dead(request.data.get("ids"))})


class AuditViewSet(mixins.ListModelMixin, viewsets.GenericViewSet):
    serializer_class = s.AuditSerializer
    queryset = AuditEntry.objects.select_related("staff").order_by("-id")


@api_view(["GET", "PUT"])
def agency_settings(request: Request) -> Response:
    row = AgencySettings.load()
    if request.method == "PUT":
        serializer = s.SettingsSerializer(row, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        row = serializer.save(updated_by=request.user)
        write_audit(
            request.user, "UPDATE", "AgencySettings", 1, {k: str(v) for k, v in serializer.validated_data.items()}
        )
    return Response(s.SettingsSerializer(row).data)


@api_view(["GET"])
def health(request: Request) -> Response:
    from apps.agent.llm import resilience
    from apps.conversations.models import Message as Msg

    since = timezone.now() - dt.timedelta(hours=24)
    runs = AgentRun.objects.filter(started_at__gte=since)
    agg = runs.aggregate(
        avg=Avg("latency_ms"), tokens_in=Sum("input_tokens"), tokens_out=Sum("output_tokens"), cost=Sum("cost_usd")
    )
    return Response(
        {
            "circuit_open": resilience.is_open(),
            "unhandled_inbound": Msg.objects.filter(
                direction="INBOUND", handled_by_run__isnull=True, gate_outcome=""
            ).count(),
            "pending_outbound": Msg.objects.filter(direction="OUTBOUND", status="PENDING").count(),
            "failed_sends_24h": Msg.objects.filter(
                direction="OUTBOUND", status="FAILED", created_at__gte=timezone.now() - dt.timedelta(days=1)
            ).count(),
            "runs_24h": runs.count(),
            "avg_latency_ms": round(agg["avg"] or 0),
            "tokens_in": agg["tokens_in"] or 0,
            "tokens_out": agg["tokens_out"] or 0,
            "cost_usd": float(agg["cost"] or 0),
            "failed_runs_24h": AgentRun.objects.filter(
                started_at__gte=timezone.now() - dt.timedelta(days=1), outcome__in=["ERROR", "BLOCKED_BY_CHECK"]
            ).count(),
            "dead_events": InboundEvent.objects.filter(status="DEAD").count(),
            "outcomes_24h": dict(runs.values_list("outcome").annotate(n=Count("id"))),
            "handoffs_by_category_7d": dict(
                Handoff.objects.filter(created_at__gte=timezone.now() - dt.timedelta(days=7))
                .values_list("category")
                .annotate(n=Count("id"))
            ),
            "open_handoffs": Handoff.objects.filter(resolved_at__isnull=True).count(),
            "needs_input": ViewingRequest.objects.filter(status="AWAITING_STAFF").count(),
            "needs_you": Conversation.objects.filter(
                Q(status=ConversationStatus.AWAITING_HUMAN)
                | Exists(ViewingRequest.objects.filter(conversation=OuterRef("pk"), status="AWAITING_STAFF"))
            ).count(),
        }
    )


@api_view(["GET"])
def forms(request: Request) -> Response:
    from apps.conversations.forms import qualification_form_spec

    return Response(qualification_form_spec())


# --- simulator ---------------------------------------------------------------------------------


def _require_sim() -> None:
    if not settings.SIMULATOR_UI_ENABLED:
        raise PermissionDenied("The simulator is disabled.")


def _signed_post(path: str, payload: dict[str, Any]) -> httpx.Response:
    raw = json.dumps(payload).encode()
    ts = str(time.time())
    return httpx.post(
        settings.INTERNAL_BASE_URL + path,
        content=raw,
        timeout=15,
        headers={
            "Content-Type": "application/json",
            "X-Sim-Timestamp": ts,
            "X-Sim-Signature": simulator_signature(settings.SIMULATOR_SECRET, ts, raw),
        },
    )


@api_view(["POST"])
@authentication_classes([])
@permission_classes([AllowAny])
def sim_send(request: Request) -> Response:
    """The simulator sends correctly SIGNED webhooks to the real edge, so every code path is the real one."""
    _require_sim()
    data = request.data
    sid = data.get("sid") or f"SIM{uuid.uuid4().hex[:28]}"
    payload: dict[str, Any] = {
        "MessageSid": sid,
        "From": f"whatsapp:{data['phone']}",
        "Body": data.get("text", ""),
        "ProfileName": data.get("profile_name", ""),
    }
    if data.get("reply_to_sid"):
        payload["OriginalRepliedMessageSid"] = data["reply_to_sid"]
    if data.get("media"):
        payload |= {"NumMedia": "1", "MediaContentType0": "image/jpeg"}
    if data.get("form_response"):
        payload["FormResponse"] = data["form_response"]
    response = _signed_post("/webhooks/simulator/", payload)
    return Response({"sid": sid, "accepted": response.status_code == 200}, status=response.status_code)


@api_view(["GET"])
@authentication_classes([])
@permission_classes([AllowAny])
def sim_history(request: Request) -> Response:
    _require_sim()
    phone = request.query_params.get("phone", "")
    messages = (
        Message.objects.filter(conversation__lead__phone_number=phone)
        .exclude(gate_outcome__in=[])
        .order_by("created_at", "id")
    )
    return Response(
        [
            {
                "id": m.pk,
                "sid": m.provider_message_id,
                "direction": m.direction,
                "body": m.body,
                "status": m.status,
                "content_type": m.content_type,
                "payload": m.payload,
                "sender": m.sender,
                "created_at": m.created_at,
            }
            for m in messages
        ]
    )


@api_view(["POST"])
@authentication_classes([])
@permission_classes([AllowAny])
def sim_receipt(request: Request) -> Response:
    _require_sim()
    response = _signed_post(
        "/webhooks/simulator/status/", {"sid": request.data["sid"], "status": request.data["status"]}
    )
    return Response(status=response.status_code)


@api_view(["POST"])
@authentication_classes([])
@permission_classes([AllowAny])
def sim_clock(request: Request) -> Response:
    """Dev/demo only: advance time, then run the sweepers that react to time passing."""
    _require_sim()
    if not settings.SIM_CLOCK_ENABLED:
        raise PermissionDenied("Set SIM_CLOCK_ENABLED=1 to use clock control.")
    from apps.core import clock
    from apps.core.tasks import resend_pending, sweep_handoffs, sweep_viewings

    if request.data.get("reset"):
        clock.reset()
    else:
        clock.advance(float(request.data.get("hours", 0)))
    return Response(
        {"viewings": sweep_viewings(), "handoffs": sweep_handoffs(), "resent": resend_pending(), "now": timezone.now()}
    )


@api_view(["GET", "POST", "DELETE"])
def assistant_messages(request: Request) -> Response:
    """The signed-in staff member's private chat with the operations assistant."""
    from apps.agent.tasks import run_staff_assistant

    if request.method == "DELETE":
        StaffChatMessage.objects.filter(staff=request.user).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)
    if request.method == "POST":
        text = str(request.data.get("text", "")).strip()
        if not text or len(text) > 2000:
            raise ValidationError("Write a message (up to 2000 characters).")
        message = StaffChatMessage.objects.create(staff=request.user, role="USER", content=text)
        transaction.on_commit(lambda: run_staff_assistant.delay(message.pk))
        return Response(s.StaffChatMessageSerializer(message).data, status=status.HTTP_201_CREATED)
    rows = StaffChatMessage.objects.filter(staff=request.user).prefetch_related("actions").order_by("id")[:200]
    return Response(s.StaffChatMessageSerializer(rows, many=True).data)


@api_view(["POST"])
def assistant_action(request: Request, action_id: int, decision: str) -> Response:
    from apps.agent.staff_assistant import actions

    action = ProposedAction.objects.filter(pk=action_id, staff=request.user).first()
    if action is None or decision not in {"approve", "dismiss"}:
        raise ValidationError("Unknown action.")
    try:
        action = (
            actions.approve(action, request.user) if decision == "approve" else actions.dismiss(action, request.user)
        )
    except actions.ActionFailed as exc:
        return Response({"detail": str(exc)}, status=status.HTTP_409_CONFLICT)
    return Response(s.ProposedActionSerializer(action).data)
