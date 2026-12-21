"""Channel adapters behind one Protocol. The simulator is the default; Twilio is a real-shaped adapter
that has not been run against live WhatsApp (the README says so)."""

from __future__ import annotations

import uuid
from typing import Protocol

import httpx
from django.conf import settings

from apps.realtime.events import publish, simulator_group


class ChannelTransientError(Exception):
    """Worth retrying: network trouble, 429, 5xx."""


class ChannelPermanentError(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


class Channel(Protocol):
    def send_text(self, to_phone: str, body: str) -> str:
        """Send and return the provider's message id."""


class SimulatorChannel:
    def send_text(self, to_phone: str, body: str) -> str:
        sid = f"SIMOUT{uuid.uuid4().hex[:24]}"
        publish("sim.message", {"sid": sid, "to": to_phone, "body": body}, [simulator_group(to_phone)])
        return sid


class TwilioChannel:
    def __init__(self, client: httpx.Client | None = None) -> None:
        self._client = client or httpx.Client(timeout=15)

    def send_text(self, to_phone: str, body: str) -> str:
        url = f"https://api.twilio.com/2010-04-01/Accounts/{settings.TWILIO_ACCOUNT_SID}/Messages.json"
        try:
            response = self._client.post(
                url,
                data={"From": f"whatsapp:{settings.TWILIO_WHATSAPP_FROM}", "To": f"whatsapp:{to_phone}", "Body": body},
                auth=(settings.TWILIO_ACCOUNT_SID, settings.TWILIO_AUTH_TOKEN),
            )
        except httpx.TransportError as exc:
            raise ChannelTransientError(str(exc)) from exc
        if response.status_code == 429 or response.status_code >= 500:
            raise ChannelTransientError(f"Twilio HTTP {response.status_code}")
        if response.status_code >= 400:
            payload = response.json() if response.content else {}
            raise ChannelPermanentError(
                str(payload.get("code", response.status_code)), payload.get("message", "rejected")
            )
        return str(response.json()["sid"])


def get_channel() -> Channel:
    return TwilioChannel() if settings.CHANNEL == "TWILIO_WHATSAPP" else SimulatorChannel()
