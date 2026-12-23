from enum import StrEnum


class Channel(StrEnum):
    WHATSAPP = "WHATSAPP"


class ConversationStatus(StrEnum):
    BOT_ACTIVE = "BOT_ACTIVE"
    AWAITING_HUMAN = "AWAITING_HUMAN"
    HUMAN_ACTIVE = "HUMAN_ACTIVE"
    CLOSED = "CLOSED"


class Direction(StrEnum):
    INBOUND = "INBOUND"
    OUTBOUND = "OUTBOUND"


class Sender(StrEnum):
    LEAD = "LEAD"
    BOT = "BOT"
    STAFF = "STAFF"
    SYSTEM = "SYSTEM"


class ContentType(StrEnum):
    TEXT = "TEXT"
    FORM_REQUEST = "FORM_REQUEST"
    FORM_RESPONSE = "FORM_RESPONSE"
    UNSUPPORTED_MEDIA = "UNSUPPORTED_MEDIA"


class MessageStatus(StrEnum):
    RECEIVED = "RECEIVED"
    PENDING = "PENDING"
    SENT = "SENT"
    DELIVERED = "DELIVERED"
    READ = "READ"
    FAILED = "FAILED"


# Status moves only forward; a late SENT callback never overwrites READ.
MESSAGE_STATUS_ORDER = {
    MessageStatus.PENDING: 0,
    MessageStatus.SENT: 1,
    MessageStatus.DELIVERED: 2,
    MessageStatus.READ: 3,
}


class HandoffCategory(StrEnum):
    # Raised by the bot
    LEAD_REQUESTED_HUMAN = "LEAD_REQUESTED_HUMAN"
    COMPLAINT = "COMPLAINT"
    PRICE_NEGOTIATION = "PRICE_NEGOTIATION"
    QUESTION_OUTSIDE_SCOPE = "QUESTION_OUTSIDE_SCOPE"
    ACCESS_PROBLEM = "ACCESS_PROBLEM"
    CONTACT_PREFERENCE = "CONTACT_PREFERENCE"
    # Raised by the system
    REPLY_BLOCKED_BY_CHECK = "REPLY_BLOCKED_BY_CHECK"
    AI_UNAVAILABLE = "AI_UNAVAILABLE"
    UNSUPPORTED_CONTENT = "UNSUPPORTED_CONTENT"
    FLOOD_THROTTLED = "FLOOD_THROTTLED"
    # Raised by staff
    STAFF_TAKEOVER = "STAFF_TAKEOVER"


MODEL_SELECTABLE_CATEGORIES = (
    HandoffCategory.LEAD_REQUESTED_HUMAN,
    HandoffCategory.COMPLAINT,
    HandoffCategory.PRICE_NEGOTIATION,
    HandoffCategory.QUESTION_OUTSIDE_SCOPE,
    HandoffCategory.ACCESS_PROBLEM,
    HandoffCategory.CONTACT_PREFERENCE,
)


class HandoffPriority(StrEnum):
    NORMAL = "NORMAL"
    URGENT = "URGENT"


class HandoffRaisedBy(StrEnum):
    BOT = "BOT"
    SYSTEM = "SYSTEM"
    STAFF = "STAFF"


class ShortlistStatus(StrEnum):
    PITCHED = "PITCHED"
    INTERESTED = "INTERESTED"
    REJECTED = "REJECTED"
    VIEWING_REQUESTED = "VIEWING_REQUESTED"
    VIEWING_BOOKED = "VIEWING_BOOKED"
    UNAVAILABLE = "UNAVAILABLE"  # the listing was removed


class InstructionStatus(StrEnum):
    ACTIVE = "ACTIVE"
    REVOKED = "REVOKED"
    EXPIRED = "EXPIRED"
    SUPERSEDED = "SUPERSEDED"


class SummarySource(StrEnum):
    MODEL = "MODEL"
    STAFF_EDIT = "STAFF_EDIT"
