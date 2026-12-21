"""Loads the fictional agency 'Maple & Co': 5 areas, 15 listings, FAQ/policy documents, 2 staff, 2 open houses."""

from __future__ import annotations

import datetime as dt
from typing import Any
from zoneinfo import ZoneInfo

from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from apps.catalog.models import Area, Document, Listing
from apps.catalog.services import index_document, index_listing
from apps.core.models import AgencySettings
from apps.people.models import Staff
from apps.viewings.models import Viewing

AREAS = ["Elm District", "Oak Hill", "Riverside", "Old Town", "Harbor View"]
# ref, title, address, area, type, beds, baths, sqm, price, features, access, info, secret, description
LISTINGS = [
    (
        "ML-0001",
        "Sunny 2-bed on Elm",
        "12 Elm St",
        "Elm District",
        "APARTMENT",
        2,
        1,
        78,
        385_000,
        ["parking", "balcony"],
        "LOCKBOX",
        "A lockbox hangs on the front gate; our agent can also meet you.",
        "Lockbox code 4821",
        "Bright corner flat near the park with a south-facing balcony and a covered parking space.",
    ),
    (
        "ML-0002",
        "Quiet 2-bed on Oak",
        "9 Oak Ave",
        "Oak Hill",
        "APARTMENT",
        2,
        1,
        76,
        392_000,
        ["garden"],
        "AGENT_MEETS",
        "Our agent meets you at the front door.",
        "",
        "Calm second-floor flat on a leafy street, shared garden, five minutes from the school.",
    ),
    (
        "ML-0003",
        "Family house by the river",
        "44 Willow Lane",
        "Riverside",
        "HOUSE",
        4,
        2,
        165,
        640_000,
        ["garden", "garage", "fireplace"],
        "SMART_LOCK",
        "Smart lock: a one-time code is shared once a viewing is confirmed.",
        "Door code 7305",
        "Detached family home with a large garden backing onto the river path and a double garage.",
    ),
    (
        "ML-0004",
        "Compact studio in Old Town",
        "3 Mill Row",
        "Old Town",
        "STUDIO",
        0,
        1,
        34,
        169_000,
        ["elevator"],
        "KEY_PICKUP",
        "Pick up the key from our office on Mill Row.",
        "",
        "Efficient studio in a restored mill building, ideal for a first purchase or investment.",
    ),
    (
        "ML-0005",
        "Harbor view penthouse",
        "1 Quay Tower",
        "Harbor View",
        "APARTMENT",
        3,
        2,
        140,
        925_000,
        ["terrace", "parking", "elevator", "concierge"],
        "AGENT_MEETS",
        "A concierge and our agent receive visitors in the lobby.",
        "",
        "Top-floor penthouse with a wraparound terrace and open water views.",
    ),
    (
        "ML-0006",
        "Townhouse near the park",
        "28 Elm Terrace",
        "Elm District",
        "TOWNHOUSE",
        3,
        2,
        120,
        515_000,
        ["garden", "parking"],
        "LOCKBOX",
        "Lockbox on the side gate.",
        "Lockbox code 1190",
        "Three-storey townhouse with a south garden, two minutes from the park.",
    ),
    (
        "ML-0007",
        "Starter 1-bed on Oak",
        "21 Oak Ave",
        "Oak Hill",
        "APARTMENT",
        1,
        1,
        52,
        229_000,
        ["balcony"],
        "AGENT_MEETS",
        "Our agent meets you at the front door.",
        "",
        "Tidy one-bedroom with a balcony, recently renovated kitchen and low service charges.",
    ),
    (
        "ML-0008",
        "Riverside loft",
        "7 Dock Road",
        "Riverside",
        "APARTMENT",
        2,
        2,
        98,
        455_000,
        ["elevator", "balcony"],
        "SMART_LOCK",
        "Smart lock: code shared once a viewing is confirmed.",
        "Door code 3382",
        "Open-plan loft with exposed brick, floor-to-ceiling windows and river views.",
    ),
    (
        "ML-0009",
        "Old Town cottage",
        "5 Cobble Lane",
        "Old Town",
        "HOUSE",
        2,
        1,
        88,
        349_000,
        ["garden", "fireplace"],
        "KEY_PICKUP",
        "Key from our office on Mill Row.",
        "",
        "Charming two-bedroom cottage with a small walled garden on a cobbled lane.",
    ),
    (
        "ML-0010",
        "Spacious 3-bed on Elm",
        "60 Elm St",
        "Elm District",
        "APARTMENT",
        3,
        2,
        112,
        479_000,
        ["parking", "elevator"],
        "AGENT_MEETS",
        "Our agent meets you at the front door.",
        "",
        "Large third-floor apartment, two bathrooms and secure parking.",
    ),
    (
        "ML-0011",
        "Harbor studio",
        "9 Pier Street",
        "Harbor View",
        "STUDIO",
        0,
        1,
        38,
        199_000,
        ["elevator", "concierge"],
        "AGENT_MEETS",
        "A concierge receives visitors in the lobby.",
        "",
        "Studio steps from the water with a concierge and a gym on site.",
    ),
    (
        "ML-0012",
        "Oak Hill family home",
        "88 Hilltop Rd",
        "Oak Hill",
        "HOUSE",
        4,
        3,
        190,
        735_000,
        ["garden", "garage", "pool"],
        "SMART_LOCK",
        "Smart lock: code shared once a viewing is confirmed.",
        "Door code 9054",
        "Five-minute walk to the school, with a pool, a large garden and a double garage.",
    ),
    (
        "ML-0013",
        "Elm District 2-bed with garden",
        "30 Elm St",
        "Elm District",
        "APARTMENT",
        2,
        1,
        80,
        399_000,
        ["garden", "parking"],
        "LOCKBOX",
        "Lockbox on the front gate.",
        "Lockbox code 6617",
        "Ground-floor flat with a private garden, very close to the park.",
    ),
    (
        "ML-0014",
        "Riverside 1-bed",
        "15 Dock Road",
        "Riverside",
        "APARTMENT",
        1,
        1,
        58,
        259_000,
        ["balcony", "elevator"],
        "SMART_LOCK",
        "Smart lock: code shared once a viewing is confirmed.",
        "Door code 2271",
        "Light one-bedroom with a balcony overlooking the river.",
    ),
    (
        "ML-0015",
        "Old Town loft",
        "11 Mill Row",
        "Old Town",
        "APARTMENT",
        2,
        1,
        84,
        372_000,
        ["elevator"],
        "KEY_PICKUP",
        "Key from our office on Mill Row.",
        "",
        "Converted mill loft with high ceilings and original beams.",
    ),
]
DOCUMENTS = [
    (
        "FAQ",
        "How viewings work",
        "Viewings are arranged by our team. Tell us the listing and when suits you, and we will suggest times. A viewing usually takes thirty minutes. You can cancel any time by telling us.",
    ),
    (
        "FAQ",
        "Fees and costs",
        "Buyers do not pay Maple & Co any fee. Typical extra costs are legal fees, a survey and local transfer taxes. Our team can point you to independent advisers, but we do not give legal or financial advice.",
    ),
    (
        "FAQ",
        "Making an offer",
        "Offers are made through our team. Price discussions are handled by a human agent, not by the assistant. Tell the assistant you would like to make an offer and it will hand over to a team member.",
    ),
    (
        "POLICY",
        "Privacy and messaging",
        "We only message you about properties you asked about. Reply STOP at any time to stop all messages. We never share your number with third parties. Messages from the assistant are answered by an AI; a human team supports it.",
    ),
    (
        "NEIGHBORHOOD",
        "Elm District",
        "Elm District is a calm residential area next to the city park, with cafes on Elm Street and a tram stop two minutes away. Popular with young families and first-time buyers.",
    ),
    (
        "NEIGHBORHOOD",
        "Oak Hill",
        "Oak Hill sits on a leafy ridge with two primary schools and a small market. It is quiet, safe and good for children, with a twenty minute drive into town.",
    ),
    (
        "NEIGHBORHOOD",
        "Riverside and Harbor View",
        "Riverside has a cycle path along the water and several restaurants. Harbor View is the most urban area, with marina views, a concierge-style building culture and the best transport links.",
    ),
]


class Command(BaseCommand):
    help = "Load the fictional Maple & Co demo data (safe to run twice)."

    @transaction.atomic
    def handle(self, *args: Any, **options: Any) -> None:
        AgencySettings.load()
        areas = {
            name: Area.objects.get_or_create(slug=name.lower().replace(" ", "-"), defaults={"name": name})[0]
            for name in AREAS
        }
        for ref, title, addr, area, ptype, beds, baths, sqm, price, feats, access, info, secret, desc in LISTINGS:
            listing, created = Listing.objects.get_or_create(
                ref=ref,
                defaults={
                    "title": title,
                    "address_line": addr,
                    "area": areas[area],
                    "city": "Springfield",
                    "property_type": ptype,
                    "bedrooms": beds,
                    "bathrooms": baths,
                    "floor_area_sqm": sqm,
                    "price": price * 100,
                    "features": feats,
                    "access_method": access,
                    "access_info": info,
                    "access_secret": secret,
                    "description": desc,
                    "available_from": timezone.now().date() + dt.timedelta(days=14),
                },
            )
            if created:
                index_listing(listing)
        for kind, title, body in DOCUMENTS:
            doc, created = Document.objects.get_or_create(title=title, defaults={"kind": kind, "body": body})
            if created:
                index_document(doc)
        sara, _ = Staff.objects.get_or_create(
            email="sara@maple.test",
            defaults={
                "name": "Sara Lee",
                "display_name": "Sara",
                "public_phone": "+15550100",
                "public_email": "sara@maple.test",
                "share_contact_with_leads": True,
            },
        )
        omar, _ = Staff.objects.get_or_create(
            email="omar@maple.test", defaults={"name": "Omar Khan", "display_name": "Omar"}
        )
        for user in (sara, omar):
            if not user.has_usable_password() or not user.check_password("demo1234"):
                user.set_password("demo1234")
                user.save()
        agency_tz = ZoneInfo(AgencySettings.load().timezone)
        start = (timezone.now().astimezone(agency_tz) + dt.timedelta(days=4)).replace(
            hour=11, minute=0, second=0, microsecond=0
        )  # 11:00 agency time
        for ref in ("ML-0001", "ML-0006"):
            listing = Listing.objects.get(ref=ref)
            if not Viewing.objects.filter(listing=listing, viewing_type="OPEN_HOUSE").exists():
                Viewing.objects.create(
                    listing=listing,
                    viewing_type="OPEN_HOUSE",
                    starts_at=start,
                    ends_at=start + dt.timedelta(hours=2),
                    capacity=12,
                    host=sara,
                )
                start += dt.timedelta(days=1)
        self.stdout.write(
            self.style.SUCCESS("Demo data loaded. Staff: sara@maple.test / omar@maple.test, password demo1234")
        )
