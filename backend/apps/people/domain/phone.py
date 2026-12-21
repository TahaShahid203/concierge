import re

_PREFIX = re.compile(r"^whatsapp:", re.IGNORECASE)


def normalize_phone(raw: str) -> str:
    """'whatsapp:+1 (415) 555-0123' -> '+14155550123'. Raises ValueError if not E.164-able."""
    cleaned = _PREFIX.sub("", raw.strip())
    digits = re.sub(r"[^\d+]", "", cleaned)
    if not re.fullmatch(r"\+[1-9]\d{7,14}", digits):
        raise ValueError(f"not an E.164 phone number: {raw!r}")
    return digits
