"""Address lookup for the listing form: Photon (OpenStreetMap data, built for search-as-you-type), US only, cached.

Photon's public server asks for fair use, so the form debounces its typing and every answer is cached. To use a paid
provider with better house-number coverage (Mapbox, Geoapify, Google), replace `_get` and `_place` and keep the shape.
"""

from __future__ import annotations

import re
from typing import Any

import httpx
from django.core.cache import cache

BASE = "https://photon.komoot.io"
HEADERS = {"User-Agent": "ConciergeDemo/1.0 (portfolio project)"}
TTL = 60 * 60 * 24
US_BOX = "-125.0,24.0,-66.0,49.6"  # lon/lat box that nudges results towards the contiguous US
STATES = {
    "Alabama": "AL", "Alaska": "AK", "Arizona": "AZ", "Arkansas": "AR", "California": "CA", "Colorado": "CO",
    "Connecticut": "CT", "Delaware": "DE", "District of Columbia": "DC", "Florida": "FL", "Georgia": "GA",
    "Hawaii": "HI", "Idaho": "ID", "Illinois": "IL", "Indiana": "IN", "Iowa": "IA", "Kansas": "KS",
    "Kentucky": "KY", "Louisiana": "LA", "Maine": "ME", "Maryland": "MD", "Massachusetts": "MA",
    "Michigan": "MI", "Minnesota": "MN", "Mississippi": "MS", "Missouri": "MO", "Montana": "MT",
    "Nebraska": "NE", "Nevada": "NV", "New Hampshire": "NH", "New Jersey": "NJ", "New Mexico": "NM",
    "New York": "NY", "North Carolina": "NC", "North Dakota": "ND", "Ohio": "OH", "Oklahoma": "OK",
    "Oregon": "OR", "Pennsylvania": "PA", "Rhode Island": "RI", "South Carolina": "SC", "South Dakota": "SD",
    "Tennessee": "TN", "Texas": "TX", "Utah": "UT", "Vermont": "VT", "Virginia": "VA", "Washington": "WA",
    "West Virginia": "WV", "Wisconsin": "WI", "Wyoming": "WY",
}  # fmt: skip


class GeocodeError(Exception):
    pass


def _place(feature: dict[str, Any]) -> dict[str, Any] | None:
    p, coords = feature.get("properties", {}), feature.get("geometry", {}).get("coordinates")
    if p.get("countrycode") != "US" or not coords:
        return None
    street = p.get("street") or p.get("name") or ""
    address_line = f"{p['housenumber']} {street}".strip() if p.get("housenumber") else street
    city = p.get("city") or p.get("town") or p.get("village") or p.get("county", "")
    state = STATES.get(p.get("state", ""), p.get("state", ""))
    second = ", ".join(x for x in (city, " ".join(x for x in (state, p.get("postcode", "")) if x)) if x)
    return {
        "label": ", ".join(x for x in (address_line, second) if x),
        "address_line": address_line,
        "second_line": second,
        "has_number": bool(p.get("housenumber")),
        "city": city,
        "state": state,
        "postal_code": p.get("postcode", ""),
        "neighborhood": p.get("district") or p.get("locality") or "",
        "latitude": coords[1],
        "longitude": coords[0],
    }


def _get(path: str, params: dict[str, Any]) -> Any:
    key = "geo:" + path + ":" + "&".join(f"{k}={params[k]}" for k in sorted(params))
    if (hit := cache.get(key)) is not None:
        return hit
    try:
        response = httpx.get(f"{BASE}/{path}", params={**params, "lang": "en"}, headers=HEADERS, timeout=6)
        response.raise_for_status()
    except httpx.HTTPError as exc:
        raise GeocodeError(
            "The address service is not reachable right now. Place the pin by hand or try again."
        ) from exc
    data = response.json().get("features", [])
    cache.set(key, data, TTL)
    return data


def _lookup(query: str) -> list[dict[str, Any]]:
    return _get("api", {"q": query.strip().lower(), "limit": 10, "bbox": US_BOX})  # type: ignore[no-any-return]


def search(query: str) -> list[dict[str, Any]]:
    features = _lookup(query)
    if not features and (m := re.match(r"^\s*\d+[a-z]?\s+(.{3,})$", query, re.I)):
        features = _lookup(
            m.group(1)
        )  # "7807 palmbrook" is not in the map data: find the street, the form adds the number
    seen: set[str] = set()
    places = []
    for feature in features:
        place = _place(feature)
        if place and place["label"] not in seen:
            seen.add(place["label"])
            places.append(place)
    return places[:6]


def reverse(latitude: float, longitude: float) -> dict[str, Any] | None:
    features = _get("reverse", {"lat": round(latitude, 5), "lon": round(longitude, 5)})
    return next(filter(None, (_place(f) for f in features)), None)
