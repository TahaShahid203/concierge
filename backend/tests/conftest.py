import datetime as dt

import pytest
from django.utils import timezone

from apps.catalog.models import Area, Listing
from apps.conversations.models import Conversation
from apps.people.models import Lead, Staff


@pytest.fixture
def staff(db):
    return Staff.objects.create_user("sara@maple.test", "pw", name="Sara Lee", display_name="Sara")


@pytest.fixture
def staff2(db):
    return Staff.objects.create_user("omar@maple.test", "pw", name="Omar K")


@pytest.fixture
def area(db):
    return Area.objects.create(name="Elm District", slug="elm-district")


@pytest.fixture
def listing(db, area):
    return Listing.objects.create(
        ref="ML-0001",
        title="Sunny 2-bed on Elm",
        address_line="12 Elm St",
        area=area,
        city="Springfield",
        property_type="APARTMENT",
        bedrooms=2,
        bathrooms=1,
        price=38_500_000,
        description="Bright corner flat near the park.",
        features=["parking", "balcony"],
        access_method="LOCKBOX",
        access_info="Lockbox on the front gate.",
        access_secret="Code 4821",
    )


@pytest.fixture
def listing2(db, area):
    return Listing.objects.create(
        ref="ML-0002",
        title="Quiet 2-bed on Oak",
        address_line="9 Oak Ave",
        area=area,
        city="Springfield",
        property_type="APARTMENT",
        bedrooms=2,
        bathrooms=1,
        price=39_200_000,
        features=["garden"],
    )


@pytest.fixture
def lead(db):
    return Lead.objects.create(phone_number="+14155550123", name="Dana")


@pytest.fixture
def conversation(db, lead):
    return Conversation.objects.create(lead=lead, last_inbound_at=timezone.now())


@pytest.fixture
def t0():
    return timezone.now().replace(microsecond=0) + dt.timedelta(days=2)
