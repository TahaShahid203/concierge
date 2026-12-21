from enum import StrEnum


class Timeline(StrEnum):
    ASAP = "ASAP"
    ONE_TO_THREE_MONTHS = "ONE_TO_THREE_MONTHS"
    THREE_TO_SIX_MONTHS = "THREE_TO_SIX_MONTHS"
    BROWSING = "BROWSING"


class Qualification(StrEnum):
    NEW = "NEW"
    QUALIFYING = "QUALIFYING"
    QUALIFIED = "QUALIFIED"
    UNQUALIFIED = "UNQUALIFIED"


class ConsentEventType(StrEnum):
    OPT_OUT = "OPT_OUT"
    OPT_IN = "OPT_IN"
