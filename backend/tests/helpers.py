import json
import time

from django.conf import settings
from django.test import Client

from apps.ingest.domain.signature import simulator_signature
from apps.ingest.models import InboundEvent


def post_simulator(sid: str, phone: str, body: str, **extra) -> object:
    """Send a correctly signed webhook through the real edge view."""
    payload = {
        "MessageSid": sid,
        "From": f"whatsapp:{phone}",
        "Body": body,
        "ProfileName": extra.pop("profile", ""),
        **extra,
    }
    raw = json.dumps(payload).encode()
    ts = str(time.time())
    return Client().post(
        "/webhooks/simulator/",
        data=raw,
        content_type="application/json",
        HTTP_X_SIM_TIMESTAMP=ts,
        HTTP_X_SIM_SIGNATURE=simulator_signature(settings.SIMULATOR_SECRET, ts, raw),
    )


def event_for(sid: str) -> InboundEvent:
    return InboundEvent.objects.get(provider="SIMULATOR", provider_event_id=sid)
