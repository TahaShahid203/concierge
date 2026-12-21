from __future__ import annotations

from django.conf import settings
from django.db import models

from apps.conversations.domain.enums import (
    Channel,
    ContentType,
    ConversationStatus,
    Direction,
    HandoffCategory,
    HandoffPriority,
    HandoffRaisedBy,
    InstructionStatus,
    MessageStatus,
    Sender,
    ShortlistStatus,
    SummarySource,
)
from apps.core.fields import enum_check, enum_field
from apps.core.models import SoftDeleteModel


class Conversation(SoftDeleteModel):
    """One per lead per channel. A returning lead reopens it instead of starting a new one."""

    lead = models.ForeignKey("people.Lead", on_delete=models.PROTECT, related_name="conversations")
    channel = enum_field(Channel, default=Channel.WHATSAPP)
    status = enum_field(ConversationStatus, default=ConversationStatus.BOT_ACTIVE)
    assigned_to = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="conversations"
    )
    message_count = models.PositiveIntegerField(default=0)
    unread_count = models.PositiveIntegerField(default=0, help_text="Inbound messages staff have not opened yet.")
    last_message_at = models.DateTimeField(null=True, blank=True, db_index=True)
    last_message_preview = models.CharField(max_length=160, blank=True)
    last_inbound_at = models.DateTimeField(
        null=True, blank=True, help_text="Drives WhatsApp's 24-hour free-form window."
    )
    closed_at = models.DateTimeField(null=True, blank=True)
    turn_due_at = models.DateTimeField(null=True, blank=True, help_text="Debounce: when the next agent turn may start.")
    lease_owner = models.CharField(max_length=64, blank=True)
    lease_expires_at = models.DateTimeField(null=True, blank=True)

    class Meta(SoftDeleteModel.Meta):
        constraints = [
            models.UniqueConstraint(
                fields=["lead", "channel"],
                condition=models.Q(deleted_at__isnull=True),
                name="conversation_one_per_lead_channel",
            ),
            models.CheckConstraint(
                condition=~models.Q(status=ConversationStatus.HUMAN_ACTIVE) | models.Q(assigned_to__isnull=False),
                name="conversation_human_active_has_owner",
            ),
            enum_check("conversation_status_valid", "status", ConversationStatus),
            enum_check("conversation_channel_valid", "channel", Channel),
        ]


class Message(models.Model):
    id = models.BigAutoField(primary_key=True)
    conversation = models.ForeignKey(Conversation, on_delete=models.PROTECT, related_name="messages")
    direction = enum_field(Direction)
    sender = enum_field(Sender)
    content_type = enum_field(ContentType, default=ContentType.TEXT)
    payload = models.JSONField(
        null=True, blank=True, help_text="Form spec id (outbound) or submitted values (inbound)."
    )
    body = models.TextField(blank=True)
    provider_message_id = models.CharField(max_length=80, null=True, blank=True)
    reply_to = models.ForeignKey(
        "self",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="replies",
        help_text="WhatsApp quoted reply target.",
    )
    status = enum_field(MessageStatus, default=MessageStatus.RECEIVED)
    send_attempts = models.PositiveSmallIntegerField(default=0)
    error = models.TextField(blank=True)
    handled_by_run = models.ForeignKey(
        "agent.AgentRun", null=True, blank=True, on_delete=models.SET_NULL, related_name="handled_messages"
    )
    gate_outcome = models.CharField(
        max_length=30,
        blank=True,
        help_text="Set when the pre-agent gate dealt with the message (OPT_OUT, HUMAN_OWNS, MEDIA, ...).",
    )
    produced_by_run = models.ForeignKey(
        "agent.AgentRun", null=True, blank=True, on_delete=models.SET_NULL, related_name="produced_messages"
    )
    created_at = models.DateTimeField(db_index=True)

    class Meta:
        indexes = [models.Index(fields=["conversation", "created_at", "id"], name="message_conv_order")]
        constraints = [
            models.UniqueConstraint(
                fields=["provider_message_id"],
                condition=models.Q(provider_message_id__isnull=False),
                name="message_provider_id_unique",
            ),
            enum_check("message_direction_valid", "direction", Direction),
            enum_check("message_sender_valid", "sender", Sender),
            enum_check("message_content_type_valid", "content_type", ContentType),
            enum_check("message_status_valid", "status", MessageStatus),
        ]


class Handoff(models.Model):
    conversation = models.ForeignKey(Conversation, on_delete=models.PROTECT, related_name="handoffs")
    category = enum_field(HandoffCategory)
    priority = enum_field(HandoffPriority, default=HandoffPriority.NORMAL)
    raised_by = enum_field(HandoffRaisedBy)
    lead_wants = models.TextField()
    already_done = models.TextField()
    human_must_do = models.TextField()
    context = models.JSONField(
        default=dict, help_text="Code-appended: answered/unanswered intents, shortlist, lead facts."
    )
    due_at = models.DateTimeField(null=True, blank=True)
    overdue_notified_at = models.DateTimeField(null=True, blank=True)
    resolution_note = models.TextField(blank=True)
    resolved_at = models.DateTimeField(null=True, blank=True)
    resolved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["conversation"],
                condition=models.Q(resolved_at__isnull=True),
                name="handoff_one_open_per_conversation",
            ),
            enum_check("handoff_category_valid", "category", HandoffCategory),
            enum_check("handoff_priority_valid", "priority", HandoffPriority),
            enum_check("handoff_raised_by_valid", "raised_by", HandoffRaisedBy),
        ]


class ConversationListing(models.Model):
    """The shortlist: listings discussed in this chat, each with a stable handle (1, 2, 3)."""

    conversation = models.ForeignKey(Conversation, on_delete=models.CASCADE, related_name="shortlist")
    listing = models.ForeignKey("catalog.Listing", on_delete=models.PROTECT, related_name="+")
    handle = models.PositiveSmallIntegerField()
    status = enum_field(ShortlistStatus, default=ShortlistStatus.PITCHED)
    first_pitched_message = models.ForeignKey(
        Message, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    last_mentioned_message = models.ForeignKey(
        Message, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["conversation", "listing"], name="shortlist_listing_once"),
            models.UniqueConstraint(fields=["conversation", "handle"], name="shortlist_handle_unique"),
            enum_check("shortlist_status_valid", "status", ShortlistStatus),
        ]


class StaffInstruction(models.Model):
    """`@agent ...` from staff. Its own table so it can never reach the send path."""

    conversation = models.ForeignKey(Conversation, on_delete=models.CASCADE, related_name="instructions")
    staff = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    text = models.CharField(max_length=500)
    status = enum_field(InstructionStatus, default=InstructionStatus.ACTIVE)
    expires_at = models.DateTimeField(null=True, blank=True)
    revoked_at = models.DateTimeField(null=True, blank=True)
    revoked_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    access_secret_listings = models.ManyToManyField(
        "catalog.Listing",
        blank=True,
        related_name="+",
        help_text="Listings whose access secret the bot may share because staff explicitly allowed it.",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [enum_check("instruction_status_valid", "status", InstructionStatus)]


class ConversationSummary(models.Model):
    """Append-only versions of the rolling summary. The latest row is the current one."""

    conversation = models.ForeignKey(Conversation, on_delete=models.CASCADE, related_name="summaries")
    text = models.TextField()
    through_message = models.ForeignKey(Message, null=True, on_delete=models.SET_NULL, related_name="+")
    source = enum_field(SummarySource, default=SummarySource.MODEL)
    model = models.CharField(max_length=120, blank=True)
    prompt_version = models.CharField(max_length=40, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        get_latest_by = "id"
        constraints = [enum_check("summary_source_valid", "source", SummarySource)]
