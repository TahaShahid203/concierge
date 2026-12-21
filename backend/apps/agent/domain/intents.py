"""Which tool outcomes resolve which intent. The harness checks this, not the model."""

from apps.agent.domain.enums import Intent

RESOLVING_TOOLS: dict[Intent, frozenset[str]] = {
    Intent.GREETING_OR_SMALLTALK: frozenset(),
    Intent.LISTING_SEARCH: frozenset({"search_listings"}),
    Intent.LISTING_QUESTION: frozenset({"get_listing", "search_documents"}),
    Intent.ACCESS_QUESTION: frozenset({"get_access_info"}),
    Intent.VIEWING_REQUEST: frozenset({"request_viewing", "offer_viewing_time"}),
    Intent.VIEWING_STATUS_QUESTION: frozenset({"get_viewing_status"}),
    Intent.OFFER_RESPONSE: frozenset({"respond_to_offer"}),
    Intent.CONFIRMATION: frozenset({"answer_confirmation"}),
    Intent.CANCEL_OR_RESCHEDULE: frozenset({"cancel_viewing"}),
    Intent.LEAD_INFO: frozenset({"update_lead"}),
    Intent.STAFF_CONTACT_QUESTION: frozenset({"get_staff_contact"}),
    Intent.HUMAN_REQUEST: frozenset({"handoff_to_human"}),
    Intent.COMPLAINT: frozenset({"handoff_to_human"}),
    Intent.OUT_OF_SCOPE: frozenset({"handoff_to_human"}),
    Intent.UNCLEAR: frozenset(),
}

# These must end HANDED_OFF: the bot never argues, deflects, or tries to resolve them alone.
HANDOFF_INTENTS = frozenset({Intent.HUMAN_REQUEST, Intent.COMPLAINT, Intent.OUT_OF_SCOPE})
CLARIFY_ONLY_INTENTS = frozenset({Intent.UNCLEAR})
