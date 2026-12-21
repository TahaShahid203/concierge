def to_cents(whole_units: int | float) -> int:
    return round(whole_units * 100)


def from_cents(cents: int) -> int:
    return cents // 100


def format_money(cents: int, currency: str = "USD") -> str:
    symbol = {"USD": "$", "EUR": "€", "GBP": "£"}.get(currency, f"{currency} ")
    return f"{symbol}{cents // 100:,}"
