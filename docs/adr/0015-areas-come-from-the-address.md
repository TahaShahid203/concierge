# 0015 Areas come from the address, not from a list staff maintain

**Status:** accepted · **Date:** 2026-12-22

## Context
Listings had an `Area` (name and slug) that staff created by hand and then chose in a dropdown. That is busywork, and it is data the agency should not have to invent: an address already says where a home is. The assistant still needs areas, because leads ask for "homes in Hyde Park" and the search tool filters by area slug.

## Decision
Keep `Area` as a table the code manages, and derive it. A listing form searches an address (Photon, a search-as-you-type service on OpenStreetMap data; US only, cached) or takes a dropped map pin, which fills street, city, coordinates and the neighbourhood. On save, the area is the map's neighbourhood, otherwise the city, created on first use (`upsert_area`). The listing `ref` is generated (`ML-0001`...). Listings store `latitude` and `longitude`, which also power the Map view. The Areas page is gone from the UI.

## Rejected
- *Remove `Area` and filter by city or text:* the search tool, lead preferences and the verification checks all use area slugs, and a table keeps spelling consistent ("Hyde Park" vs "hyde park").
- *Bundle US boundary data (Census):* free, but a large dataset for a small gain, and neighbourhood names do not match official tracts.
- *Nominatim for search:* its usage policy forbids search-as-you-type, so suggestions use Photon, which is built for it. Nominatim stays out of the loop.

## Trade-off
Address search depends on a free public service, and OpenStreetMap lacks many US house numbers. When the exact number is missing, the form finds the street, keeps the number you typed, and asks you to drag the pin to the building. If it is unreachable the form still works: place the pin and type the street and city. For heavy use, swap in a paid geocoder behind `catalog/geocode.py`.
