import datetime as dt
from zoneinfo import ZoneInfo


def to_local(value: dt.datetime, tz_name: str) -> dt.datetime:
    return value.astimezone(ZoneInfo(tz_name))


def format_local(value: dt.datetime, tz_name: str) -> str:
    """'Sat 14 Dec, 11:00' in the agency's timezone."""
    local = to_local(value, tz_name)
    return f"{local:%a} {local.day} {local:%b}, {local:%H:%M}"


def format_range(start: dt.datetime, end: dt.datetime, tz_name: str) -> str:
    return f"{format_local(start, tz_name)}-{to_local(end, tz_name):%H:%M}"
