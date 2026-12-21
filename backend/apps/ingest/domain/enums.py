from enum import StrEnum


class Provider(StrEnum):
    TWILIO_WHATSAPP = "TWILIO_WHATSAPP"
    SIMULATOR = "SIMULATOR"


class InboundEventStatus(StrEnum):
    RECEIVED = "RECEIVED"
    QUEUED = "QUEUED"
    PROCESSED = "PROCESSED"
    FAILED = "FAILED"
    DEAD = "DEAD"
