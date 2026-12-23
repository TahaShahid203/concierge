"""Context engineering: the prompt is a pure function of database state. No Django here, so the
whole thing is snapshot-testable in milliseconds."""

from __future__ import annotations

from dataclasses import dataclass, field

from apps.agent import prompts
from apps.agent.domain.enums import Intent

CHARS_PER_TOKEN = 4


def estimate_tokens(text: str) -> int:
    return max(len(text) // CHARS_PER_TOKEN, 1)


@dataclass
class ShortlistItem:
    handle: int
    ref: str
    title: str
    status: str


@dataclass
class RequestItem:
    ref: str  # R12
    listing_handle: int | None
    listing_ref: str
    status: str
    offered_times: list[str] = field(default_factory=list)
    summary: str = ""


@dataclass
class HistoryLine:
    sender: str  # LEAD | BOT | STAFF
    text: str
    when: str


@dataclass
class StateBlock:
    now_local: str
    timezone: str
    lead_first_name: str
    known: dict[str, str]
    missing: list[str]
    askable: list[str]
    declined: list[str]
    stale: bool
    qualification: str
    form_eligible: bool
    shortlist: list[ShortlistItem]
    requests: list[RequestItem]
    pending_confirmations: list[str]
    last_handoff_note: str = ""
    has_confirmed_booking: bool = False
    has_cancellable: bool = False
    has_active_instruction: bool = False


@dataclass
class ContextInput:
    agency_name: str
    tone: str
    state: StateBlock
    summary: str
    instructions: list[str]
    history: list[HistoryLine]
    new_batch: list[HistoryLine]
    history_token_budget: int = 2000
    max_message_chars: int = 1000
    staff_instruction_run: bool = False


@dataclass
class BuiltContext:
    system: str
    user: str
    module_ids: list[str]
    tool_names: list[str]
    allowed_intents: list[Intent]
    prompt_version: str
    tokens: int


ALWAYS_TOOLS = [
    "declare_intents",
    "search_listings",
    "get_listing",
    "search_documents",
    "get_access_info",
    "list_open_houses",
    "request_viewing",
    "update_lead",
    "get_staff_contact",
    "handoff_to_human",
]
FIELD_LABELS = {
    "name": "name (what to call them)",
    "budget_max": "budget_max (their price range)",
    "bedrooms_min": "bedrooms_min",
    "areas_wanted": "areas_wanted",
    "timeline": "timeline (when they want to move)",
}


def available_tools(state: StateBlock) -> list[str]:
    tools = list(ALWAYS_TOOLS)
    if state.requests or state.has_confirmed_booking:
        tools.append("get_viewing_status")
    if any(r.status == "OFFERS_SENT" for r in state.requests):
        tools.append("respond_to_offer")
    if state.pending_confirmations:
        tools.append("answer_confirmation")
    if state.has_cancellable:
        tools.append("cancel_viewing")
    if state.form_eligible:
        tools.append("send_qualification_form")
    if state.has_active_instruction:
        tools += ["create_open_house", "offer_viewing_time"]
    return tools


def allowed_intents(tools: list[str]) -> list[Intent]:
    blocked: set[Intent] = set()
    if "respond_to_offer" not in tools:
        blocked.add(Intent.OFFER_RESPONSE)
    if "answer_confirmation" not in tools:
        blocked.add(Intent.CONFIRMATION)
    if "cancel_viewing" not in tools:
        blocked.add(Intent.CANCEL_OR_RESCHEDULE)
    if "get_viewing_status" not in tools:
        blocked.add(Intent.VIEWING_STATUS_QUESTION)
    return [i for i in Intent if i not in blocked]


def select_modules(state: StateBlock) -> list[str]:
    modules = []
    if state.askable and not state.pending_confirmations and not any(r.status == "OFFERS_SENT" for r in state.requests):
        modules.append("qualification")
    if state.shortlist or state.requests:
        modules.append("viewing_flow")
    if any(r.status in ("OFFERS_SENT", "AWAITING_LEAD_CONFIRM") for r in state.requests):
        modules.append("offer_handling")
    if state.shortlist or state.has_confirmed_booking:
        modules.append("access_rules")
    if len(state.shortlist) >= 2:
        modules.append("multi_listing")
    if state.has_active_instruction:
        modules.append("staff_actions")
    modules.append("handoff")
    return modules


def render_state(state: StateBlock) -> str:
    lines = [f"now: {state.now_local} ({state.timezone})"]
    known = ", ".join(f"{k}={v}" for k, v in state.known.items()) or "nothing yet"
    lines.append(f"lead: first name {state.lead_first_name or 'unknown'}; known: {known}")
    if state.missing:
        lines.append(f"still unknown: {', '.join(state.missing)}")
    if state.declined:
        lines.append(f"declined to share: {', '.join(state.declined)}")
    if state.stale:
        lines.append("lead facts are over 30 days old: reconfirm once if relevant")
    if state.shortlist:
        lines.append(
            "shortlist: " + " | ".join(f'L{i.handle} {i.ref} "{i.title}" ({i.status})' for i in state.shortlist)
        )
    for r in state.requests:
        tail = f" times: {' '.join(r.offered_times)}" if r.offered_times else (f" {r.summary}" if r.summary else "")
        lines.append(f"viewing {r.ref} for {r.listing_ref} {r.status}{tail}")
    if state.pending_confirmations:
        lines.append("awaiting the lead's YES for: " + ", ".join(state.pending_confirmations))
    if state.last_handoff_note:
        lines.append(f"recent handoff resolved by staff: {state.last_handoff_note}")
    return "<state>\n" + "\n".join(lines) + "\n</state>"


def render_history(lines: list[HistoryLine], budget_tokens: int) -> str:
    kept: list[str] = []
    used = 0
    for line in reversed(lines):
        rendered = f"[{line.sender.lower()} {line.when}] {line.text}"
        cost = estimate_tokens(rendered)
        if used + cost > budget_tokens:
            break
        kept.append(rendered)
        used += cost
    return "\n".join(reversed(kept))


def _truncate(text: str, limit: int) -> str:
    return text if len(text) <= limit else text[:limit] + " [truncated]"


def build_context(inp: ContextInput) -> BuiltContext:
    modules = select_modules(inp.state)
    fields = ", ".join(FIELD_LABELS[f] for f in inp.state.askable if f in FIELD_LABELS)
    hint = (
        "A short form is available: you may call send_qualification_form instead of asking."
        if inp.state.form_eligible
        else ""
    )
    core = prompts.render("core", agency_name=inp.agency_name, tone=inp.tone)
    version_parts = [f"core@{core.version}"]
    parts = [core.text]
    for name in modules:
        prompt = prompts.render(name, fields=fields, form_hint=hint) if name == "qualification" else prompts.load(name)
        parts.append(prompt.text)
        version_parts.append(f"{name}@{prompt.version}")
    if inp.instructions:
        parts.append(
            "<staff_instructions>\n" + "\n".join(f"- {t}" for t in inp.instructions) + "\n</staff_instructions>"
        )
    parts.append(render_state(inp.state))
    if inp.summary:
        parts.append("<conversation_summary>\n" + inp.summary + "\n</conversation_summary>")
    system = "\n\n".join(parts)

    history = render_history(inp.history, inp.history_token_budget)
    batch = "\n".join(
        f'<lead_message at="{m.when}">{_truncate(m.text, inp.max_message_chars)}</lead_message>' for m in inp.new_batch
    )
    user_parts = []
    if history:
        user_parts.append(f"<history>\n{history}\n</history>")
    if inp.staff_instruction_run and not history:
        user_parts.append(
            "Nobody has written in this conversation yet. Staff asked you to open it: write the first message to the lead now, "
            "following the staff instruction. Keep it short, friendly and about one thing."
        )
    elif inp.staff_instruction_run:
        user_parts.append(
            "Staff just added an instruction. Reply to the lead only if the instruction calls for it; otherwise declare no intents and send no messages."
        )
    else:
        user_parts.append(
            f"<new_messages>\n{batch}\n</new_messages>\nReply to the new messages. Start with declare_intents."
        )
    user = "\n\n".join(user_parts)
    tools = available_tools(inp.state)
    return BuiltContext(
        system=system,
        user=user,
        module_ids=version_parts,
        tool_names=tools,
        allowed_intents=allowed_intents(tools),
        prompt_version=",".join(version_parts),
        tokens=estimate_tokens(system) + estimate_tokens(user),
    )
