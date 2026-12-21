import json
import time

import pytest
from django.conf import settings
from django.test import Client

from apps.conversations.models import Message
from apps.ingest.domain.signature import simulator_signature
from apps.ingest.models import InboundEvent
from tests.helpers import post_simulator

pytestmark = pytest.mark.django_db(transaction=True)
PHONE = "+14155550123"


def test_unsigned_request_is_rejected_and_nothing_is_stored():
    response = Client().post("/webhooks/simulator/", data="{}", content_type="application/json")
    assert response.status_code == 403
    assert InboundEvent.objects.count() == 0


def test_tampered_body_is_rejected():
    raw = json.dumps({"MessageSid": "S1", "From": f"whatsapp:{PHONE}", "Body": "hi"}).encode()
    ts = str(time.time())
    sig = simulator_signature(settings.SIMULATOR_SECRET, ts, raw)
    response = Client().post(
        "/webhooks/simulator/",
        data=raw + b" ",
        content_type="application/json",
        HTTP_X_SIM_TIMESTAMP=ts,
        HTTP_X_SIM_SIGNATURE=sig,
    )
    assert response.status_code == 403


def test_stale_signed_request_is_rejected_as_a_replay():
    raw = json.dumps({"MessageSid": "S2", "From": f"whatsapp:{PHONE}", "Body": "hi"}).encode()
    ts = str(time.time() - 3600)
    sig = simulator_signature(settings.SIMULATOR_SECRET, ts, raw)
    response = Client().post(
        "/webhooks/simulator/",
        data=raw,
        content_type="application/json",
        HTTP_X_SIM_TIMESTAMP=ts,
        HTTP_X_SIM_SIGNATURE=sig,
    )
    assert response.status_code == 403


def test_duplicate_webhook_is_acknowledged_but_processed_once():
    first = post_simulator("SM-DUP", PHONE, "Hello there")
    second = post_simulator("SM-DUP", PHONE, "Hello there")
    assert first.json()["duplicate"] is False and second.json()["duplicate"] is True
    assert InboundEvent.objects.filter(provider_event_id="SM-DUP").count() == 1
    assert Message.objects.filter(provider_message_id="SM-DUP").count() == 1


def test_malformed_body_is_a_400():
    raw = b"not json"
    ts = str(time.time())
    response = Client().post(
        "/webhooks/simulator/",
        data=raw,
        content_type="application/json",
        HTTP_X_SIM_TIMESTAMP=ts,
        HTTP_X_SIM_SIGNATURE=simulator_signature(settings.SIMULATOR_SECRET, ts, raw),
    )
    assert response.status_code == 400
