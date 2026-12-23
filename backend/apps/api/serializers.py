from __future__ import annotations

from typing import Any

from rest_framework import serializers

from apps.agent.models import AgentRun, ProposedAction, StaffChatMessage, ToolCall
from apps.catalog.models import Area, Document, Listing
from apps.catalog.services import next_listing_ref, upsert_area
from apps.conversations.models import (
    Conversation,
    ConversationListing,
    ConversationSummary,
    Handoff,
    Message,
    StaffInstruction,
)
from apps.core.models import AgencySettings, AuditEntry
from apps.ingest.models import InboundEvent
from apps.people.models import Lead, Staff
from apps.viewings.models import Booking, Viewing, ViewingOffer, ViewingRequest


class StaffSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, required=False, min_length=8)

    class Meta:
        model = Staff
        fields = [
            "id",
            "email",
            "name",
            "display_name",
            "public_phone",
            "public_email",
            "share_contact_with_leads",
            "is_active",
            "password",
        ]

    def create(self, validated: dict[str, Any]) -> Staff:
        return Staff.objects.create_user(validated.pop("email"), validated.pop("password", None), **validated)

    def update(self, instance: Staff, validated: dict[str, Any]) -> Staff:
        password = validated.pop("password", None)
        for key, value in validated.items():
            setattr(instance, key, value)
        if password:
            instance.set_password(password)
        instance.save()
        return instance


class AreaSerializer(serializers.ModelSerializer):
    class Meta:
        model = Area
        fields = ["id", "name", "slug"]


class ListingSerializer(serializers.ModelSerializer):
    area_name = serializers.CharField(source="area.name", read_only=True)
    neighborhood = serializers.CharField(write_only=True, required=False, allow_blank=True)
    area = serializers.PrimaryKeyRelatedField(queryset=Area.objects.all(), required=False)
    ref = serializers.CharField(max_length=20, required=False)

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        """Areas are derived from the address, never typed: the map's neighbourhood, else the city."""
        neighborhood = (attrs.pop("neighborhood", "") or "").strip()
        if "area" not in attrs and (self.instance is None or neighborhood):
            name = neighborhood or attrs.get("city") or (self.instance.city if self.instance else "")
            if not name:
                raise serializers.ValidationError({"city": "Pick an address on the map or enter a city."})
            attrs["area"] = upsert_area(name)
        if "ref" not in attrs and self.instance is None:
            attrs["ref"] = next_listing_ref()
        return attrs

    class Meta:
        model = Listing
        fields = [
            "id",
            "ref",
            "title",
            "address_line",
            "area",
            "area_name",
            "city",
            "neighborhood",
            "latitude",
            "longitude",
            "property_type",
            "bedrooms",
            "bathrooms",
            "floor_area_sqm",
            "price",
            "currency",
            "status",
            "description",
            "features",
            "available_from",
            "access_method",
            "access_info",
            "access_secret",
        ]


class DocumentSerializer(serializers.ModelSerializer):
    chunk_count = serializers.SerializerMethodField()
    embedded = serializers.SerializerMethodField()

    class Meta:
        model = Document
        fields = ["id", "kind", "title", "body", "chunk_count", "embedded"]

    def get_chunk_count(self, obj: Document) -> int:
        return obj.chunks.count()

    def get_embedded(self, obj: Document) -> bool:
        from apps.catalog.embeddings import get_embedder

        return obj.chunks.filter(embedding_model=get_embedder().model_name).exists()


class LeadSerializer(serializers.ModelSerializer):
    areas_wanted = serializers.SlugRelatedField(
        many=True, slug_field="slug", queryset=Area.objects.all(), required=False
    )

    class Meta:
        model = Lead
        fields = [
            "id",
            "phone_number",
            "name",
            "email",
            "budget_min",
            "budget_max",
            "bedrooms_min",
            "areas_wanted",
            "timeline",
            "qualification",
            "qualification_reason",
            "is_opted_out",
            "crm_external_id",
            "declined_fields",
            "created_at",
        ]
        read_only_fields = ["qualification", "qualification_reason", "is_opted_out", "crm_external_id", "created_at"]


class HandoffSerializer(serializers.ModelSerializer):
    overdue = serializers.SerializerMethodField()

    class Meta:
        model = Handoff
        fields = [
            "id",
            "conversation",
            "category",
            "priority",
            "raised_by",
            "lead_wants",
            "already_done",
            "human_must_do",
            "context",
            "due_at",
            "overdue",
            "resolution_note",
            "resolved_at",
            "created_at",
        ]

    def get_overdue(self, obj: Handoff) -> bool:
        from django.utils import timezone

        return bool(obj.resolved_at is None and obj.due_at and obj.due_at < timezone.now())


class OfferSerializer(serializers.ModelSerializer):
    class Meta:
        model = ViewingOffer
        fields = ["id", "proposed_by", "starts_at", "ends_at", "status", "round"]


class ViewingRequestSerializer(serializers.ModelSerializer):
    offers = OfferSerializer(many=True, read_only=True)
    listing_ref = serializers.CharField(source="listing.ref", read_only=True)
    listing_title = serializers.CharField(source="listing.title", read_only=True)
    lead_name = serializers.CharField(source="lead.name", read_only=True)
    overdue = serializers.SerializerMethodField()
    booking_time = serializers.SerializerMethodField()

    class Meta:
        model = ViewingRequest
        fields = [
            "id",
            "conversation",
            "lead",
            "lead_name",
            "listing",
            "listing_ref",
            "listing_title",
            "viewing_type",
            "viewing",
            "lead_preference",
            "status",
            "round",
            "staff_due_at",
            "overdue",
            "expires_at",
            "offers",
            "booking_time",
            "created_at",
        ]

    def get_overdue(self, obj: ViewingRequest) -> bool:
        from django.utils import timezone

        return bool(obj.status == "AWAITING_STAFF" and obj.staff_due_at and obj.staff_due_at < timezone.now())

    def get_booking_time(self, obj: ViewingRequest) -> Any:
        return obj.booking.viewing.starts_at if obj.booking else None


class ViewingSerializer(serializers.ModelSerializer):
    listing_ref = serializers.CharField(source="listing.ref", read_only=True)
    listing_title = serializers.CharField(source="listing.title", read_only=True)
    booked = serializers.SerializerMethodField()
    host_name = serializers.CharField(source="host.name", read_only=True, default="")

    class Meta:
        model = Viewing
        fields = [
            "id",
            "listing",
            "listing_ref",
            "listing_title",
            "viewing_type",
            "starts_at",
            "ends_at",
            "capacity",
            "host",
            "host_name",
            "status",
            "booked",
        ]

    def get_booked(self, obj: Viewing) -> int:
        return obj.bookings.filter(status="CONFIRMED").count()


class BookingSerializer(serializers.ModelSerializer):
    class Meta:
        model = Booking
        fields = ["id", "viewing", "lead", "status", "created_at"]


class SummarySerializer(serializers.ModelSerializer):
    class Meta:
        model = ConversationSummary
        fields = ["id", "text", "source", "model", "created_at"]


class InstructionSerializer(serializers.ModelSerializer):
    staff_name = serializers.CharField(source="staff.name", read_only=True)
    grants = serializers.SerializerMethodField()

    class Meta:
        model = StaffInstruction
        fields = ["id", "text", "status", "staff_name", "grants", "created_at", "revoked_at"]

    def get_grants(self, obj: StaffInstruction) -> list[str]:
        return list(obj.access_secret_listings.values_list("ref", flat=True))


class ShortlistSerializer(serializers.ModelSerializer):
    ref = serializers.CharField(source="listing.ref")
    title = serializers.CharField(source="listing.title")
    price = serializers.IntegerField(source="listing.price")

    class Meta:
        model = ConversationListing
        fields = ["handle", "ref", "title", "price", "status"]


def trace_for(run: AgentRun | None) -> dict[str, Any] | None:
    if run is None:
        return None
    calls = ToolCall.objects.filter(agent_run=run).order_by("seq")
    return {
        "run_id": run.pk,
        "outcome": run.outcome,
        "intents": run.intents,
        "unresolved": run.unresolved_intents,
        "modules": run.prompt_modules,
        "model": run.model,
        "input_tokens": run.input_tokens,
        "output_tokens": run.output_tokens,
        "context_tokens": run.context_tokens,
        "latency_ms": run.latency_ms,
        "attempt": run.attempt,
        "error_code": run.error_code,
        "tool_calls": [
            {
                "seq": c.seq,
                "name": c.tool_name,
                "status": c.status,
                "arguments": c.arguments,
                "result": c.result,
                "reason": c.rejection_reason,
            }
            for c in calls
        ],
    }


class MessageSerializer(serializers.ModelSerializer):
    trace = serializers.SerializerMethodField()

    class Meta:
        model = Message
        fields = [
            "id",
            "direction",
            "sender",
            "content_type",
            "payload",
            "body",
            "status",
            "error",
            "gate_outcome",
            "created_at",
            "trace",
        ]

    def get_trace(self, obj: Message) -> dict[str, Any] | None:
        if obj.direction == "OUTBOUND" and obj.produced_by_run_id:
            return trace_for(obj.produced_by_run)
        return None


class ConversationListSerializer(serializers.ModelSerializer):
    lead_name = serializers.CharField(source="lead.name")
    lead_phone = serializers.CharField(source="lead.phone_number")
    qualification = serializers.CharField(source="lead.qualification")
    lead_deleted = serializers.SerializerMethodField()
    assigned_to_name = serializers.CharField(source="assigned_to.name", default="", read_only=True)
    handoff = serializers.SerializerMethodField()
    needs_input = serializers.SerializerMethodField()

    class Meta:
        model = Conversation
        fields = [
            "id",
            "lead",
            "lead_name",
            "lead_phone",
            "qualification",
            "lead_deleted",
            "status",
            "assigned_to",
            "assigned_to_name",
            "unread_count",
            "message_count",
            "last_message_at",
            "last_message_preview",
            "handoff",
            "needs_input",
        ]

    def get_lead_deleted(self, obj: Conversation) -> bool:
        return obj.lead.deleted_at is not None

    def get_handoff(self, obj: Conversation) -> dict[str, Any] | None:
        handoff = Handoff.objects.filter(conversation=obj, resolved_at__isnull=True).first()
        return HandoffSerializer(handoff).data if handoff else None

    def get_needs_input(self, obj: Conversation) -> int:
        return ViewingRequest.objects.filter(conversation=obj, status="AWAITING_STAFF").count()


class AgentRunSerializer(serializers.ModelSerializer):
    class Meta:
        model = AgentRun
        fields = [
            "id",
            "conversation",
            "trigger",
            "attempt",
            "model",
            "prompt_version",
            "outcome",
            "error_code",
            "error",
            "intents",
            "unresolved_intents",
            "input_tokens",
            "output_tokens",
            "latency_ms",
            "started_at",
        ]


class InboundEventSerializer(serializers.ModelSerializer):
    class Meta:
        model = InboundEvent
        fields = [
            "id",
            "provider",
            "provider_event_id",
            "status",
            "attempts",
            "last_error",
            "received_at",
            "processed_at",
        ]


class AuditSerializer(serializers.ModelSerializer):
    staff_name = serializers.CharField(source="staff.name", default="", read_only=True)

    class Meta:
        model = AuditEntry
        fields = ["id", "staff_name", "action", "model", "object_id", "changes", "created_at"]


class SettingsSerializer(serializers.ModelSerializer):
    class Meta:
        model = AgencySettings
        fields = [
            "agency_name",
            "tone",
            "timezone",
            "business_hours",
            "handoff_due_minutes",
            "viewing_staff_due_minutes",
            "updated_at",
        ]


class ProposedActionSerializer(serializers.ModelSerializer):
    class Meta:
        model = ProposedAction
        fields = ["id", "kind", "summary", "status", "result"]


class StaffChatMessageSerializer(serializers.ModelSerializer):
    actions = ProposedActionSerializer(many=True, read_only=True)

    class Meta:
        model = StaffChatMessage
        fields = ["id", "role", "content", "is_error", "actions", "created_at"]
