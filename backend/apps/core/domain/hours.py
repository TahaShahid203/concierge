import datetime as dt
from zoneinfo import ZoneInfo

DAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")


def is_open(hours: dict[str, list[str]], tz_name: str, now: dt.datetime) -> bool:
    local = now.astimezone(ZoneInfo(tz_name))
    window = hours.get(DAYS[local.weekday()])
    if not window:
        return False
    return window[0] <= local.strftime("%H:%M") < window[1]


def next_opening(hours: dict[str, list[str]], tz_name: str, now: dt.datetime) -> str:
    """Plain-language next opening, e.g. 'Mon at 09:00'. Empty if the agency never opens."""
    local = now.astimezone(ZoneInfo(tz_name))
    for offset in range(8):
        day = local + dt.timedelta(days=offset)
        window = hours.get(DAYS[day.weekday()])
        if not window:
            continue
        if offset == 0 and local.strftime("%H:%M") >= window[0]:
            continue
        return f"{day:%a} at {window[0]}"
    return ""
