from django.conf import settings
from django.db import models

from apps.agent.domain.enums import (
    ActionKind,
    ActionStatus,
    ChatRole,
    ErrorCode,
    Intent,
    RunOutcome,
    ToolStatus,
    Trigger,
)
from apps.core.fields import enum_array_field, enum_check, enum_field


class AgentRun(models.Model):
    """One AI turn (or attempt). The trace behind every bot reply."""

    id = models.BigAutoField(primary_key=True)
    conversation = models.ForeignKey("conversations.Conversation", on_delete=models.CASCADE, related_name="runs")
    trigger = enum_field(Trigger, default=Trigger.INBOUND_MESSAGES)
    attempt = models.PositiveSmallIntegerField(default=1)
    model = models.CharField(max_length=120, blank=True)
    prompt_version = models.CharField(max_length=200, blank=True)
    prompt_modules = models.JSONField(default=list, help_text="Module ids with versions used.")
    context_tokens = models.PositiveIntegerField(default=0)
    state_snapshot = models.JSONField(default=dict)
    summary = models.ForeignKey(
        "conversations.ConversationSummary", null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    instructions_used = models.ManyToManyField("conversations.StaffInstruction", blank=True, related_name="+")
    input_tokens = models.PositiveIntegerField(default=0)
    output_tokens = models.PositiveIntegerField(default=0)
    cost_usd = models.DecimalField(max_digits=10, decimal_places=6, null=True, blank=True)
    latency_ms = models.PositiveIntegerField(default=0)
    outcome = enum_field(RunOutcome, blank=True)
    error_code = enum_field(ErrorCode, blank=True)
    error = models.TextField(blank=True)
    intents = enum_array_field(Intent, blank=True)
    unresolved_intents = enum_array_field(Intent, blank=True)
    started_at = models.DateTimeField(auto_now_add=True)
    finished_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        indexes = [models.Index(fields=["conversation", "-id"], name="run_conv_recent")]
        constraints = [
            enum_check("run_trigger_valid", "trigger", Trigger),
            models.CheckConstraint(
                condition=models.Q(outcome__in=[*(o.value for o in RunOutcome), ""]), name="run_outcome_valid"
            ),
            models.CheckConstraint(
                condition=models.Q(error_code__in=[*(e.value for e in ErrorCode), ""]), name="run_error_code_valid"
            ),
            enum_check("run_intents_valid", "intents", Intent, array=True),
            enum_check("run_unresolved_valid", "unresolved_intents", Intent, array=True),
        ]


class ToolCall(models.Model):
    id = models.BigAutoField(primary_key=True)
    agent_run = models.ForeignKey(AgentRun, on_delete=models.CASCADE, related_name="tool_calls")
    seq = models.PositiveSmallIntegerField()
    tool_name = models.CharField(max_length=60)
    arguments = models.JSONField(default=dict)
    result = models.JSONField(default=dict)
    status = enum_field(ToolStatus)
    rejection_reason = models.CharField(max_length=200, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            enum_check("toolcall_status_valid", "status", ToolStatus),
            models.UniqueConstraint(fields=["agent_run", "seq"], name="toolcall_seq_unique"),
        ]


class StaffChatMessage(models.Model):
    """One line of a staff member's private chat with the operations assistant."""

    id = models.BigAutoField(primary_key=True)
    staff = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="assistant_messages")
    role = enum_field(ChatRole)
    content = models.TextField()
    trace = models.JSONField(
        default=list, blank=True, help_text="Tool calls the assistant made (assistant messages only)."
    )
    is_error = models.BooleanField(default=False)
    reply_to = models.OneToOneField(
        "self",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="reply",
        help_text="The question this assistant message answers.",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [models.Index(fields=["staff", "id"], name="staffchat_staff_id")]
        constraints = [enum_check("staffchat_role_valid", "role", ChatRole)]


class ProposedAction(models.Model):
    """A change the assistant prepared. Nothing happens until the staff member approves it."""

    staff = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="proposed_actions")
    chat_message = models.ForeignKey(
        StaffChatMessage, null=True, blank=True, on_delete=models.SET_NULL, related_name="actions"
    )
    kind = enum_field(ActionKind)
    payload = models.JSONField(default=dict)
    summary = models.TextField(help_text="Written by code from the validated payload, never by the model.")
    status = enum_field(ActionStatus, default=ActionStatus.PENDING)
    result = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    resolved_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            enum_check("action_kind_valid", "kind", ActionKind),
            enum_check("action_status_valid", "status", ActionStatus),
        ]
