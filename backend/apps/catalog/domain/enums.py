from enum import StrEnum


class PropertyType(StrEnum):
    APARTMENT = "APARTMENT"
    HOUSE = "HOUSE"
    TOWNHOUSE = "TOWNHOUSE"
    STUDIO = "STUDIO"


class ListingStatus(StrEnum):
    AVAILABLE = "AVAILABLE"
    UNDER_OFFER = "UNDER_OFFER"
    SOLD = "SOLD"


class AccessMethod(StrEnum):
    AGENT_MEETS = "AGENT_MEETS"
    LOCKBOX = "LOCKBOX"
    SMART_LOCK = "SMART_LOCK"
    KEY_PICKUP = "KEY_PICKUP"
    TENANT_OCCUPIED = "TENANT_OCCUPIED"


class DocumentKind(StrEnum):
    FAQ = "FAQ"
    POLICY = "POLICY"
    NEIGHBORHOOD = "NEIGHBORHOOD"
