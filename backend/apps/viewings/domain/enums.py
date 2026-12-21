from enum import StrEnum


class ViewingType(StrEnum):
    PRIVATE = "PRIVATE"
    OPEN_HOUSE = "OPEN_HOUSE"


class ViewingRequestStatus(StrEnum):
    AWAITING_STAFF = "AWAITING_STAFF"
    OFFERS_SENT = "OFFERS_SENT"
    AWAITING_LEAD_CONFIRM = "AWAITING_LEAD_CONFIRM"
    CONFIRMED = "CONFIRMED"
    EXPIRED = "EXPIRED"
    CANCELLED = "CANCELLED"


OPEN_REQUEST_STATUSES = (
    ViewingRequestStatus.AWAITING_STAFF,
    ViewingRequestStatus.OFFERS_SENT,
    ViewingRequestStatus.AWAITING_LEAD_CONFIRM,
)


class OfferProposedBy(StrEnum):
    STAFF = "STAFF"
    LEAD = "LEAD"


class OfferStatus(StrEnum):
    OFFERED = "OFFERED"
    ACCEPTED = "ACCEPTED"
    REJECTED = "REJECTED"
    WITHDRAWN = "WITHDRAWN"


class ViewingStatus(StrEnum):
    SCHEDULED = "SCHEDULED"
    CANCELLED = "CANCELLED"
    COMPLETED = "COMPLETED"


class BookingStatus(StrEnum):
    CONFIRMED = "CONFIRMED"
    CANCELLED = "CANCELLED"
