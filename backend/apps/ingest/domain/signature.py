"""Webhook signature checks. Twilio's signature has no timestamp, so replay defence for real
Twilio traffic is the unique MessageSid. The simulator signs with a timestamp we control."""

import base64
import hashlib
import hmac
import time
from collections.abc import Mapping

SIMULATOR_WINDOW_SECONDS = 300


def twilio_signature(auth_token: str, url: str, params: Mapping[str, str]) -> str:
    data = url + "".join(f"{key}{params[key]}" for key in sorted(params))
    digest = hmac.new(auth_token.encode(), data.encode(), hashlib.sha1).digest()
    return base64.b64encode(digest).decode()


def verify_twilio(auth_token: str, url: str, params: Mapping[str, str], signature: str) -> bool:
    if not auth_token or not signature:
        return False
    return hmac.compare_digest(twilio_signature(auth_token, url, params), signature)


def simulator_signature(secret: str, timestamp: str, body: bytes) -> str:
    return hmac.new(secret.encode(), timestamp.encode() + b"." + body, hashlib.sha256).hexdigest()


def verify_simulator(secret: str, timestamp: str, body: bytes, signature: str, now: float | None = None) -> bool:
    try:
        age = abs((now if now is not None else time.time()) - float(timestamp))
    except ValueError:
        return False
    if age > SIMULATOR_WINDOW_SECONDS or not signature:
        return False
    return hmac.compare_digest(simulator_signature(secret, timestamp, body), signature)
