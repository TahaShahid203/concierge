from enum import StrEnum


class CRMAdapterName(StrEnum):
    MOCK = "MOCK"
    GHL = "GHL"


class CRMStatus(StrEnum):
    PENDING = "PENDING"
    OK = "OK"
    FAILED = "FAILED"
