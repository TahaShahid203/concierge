"""The edge: verify, store the receipt, enqueue, answer fast. No business logic and no LLM here."""

from __future__ import annotations

import json
from typing import Any

import structlog
from django.conf import settings
from django.http import HttpRequest, HttpResponse, JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST
from prometheus_client import Counter

from apps.conversations.domain.enums import MessageStatus
from apps.conversations.send import apply_status_callback
from apps.ingest import services
from apps.ingest.domain.enums import Provider
from apps.ingest.domain.signature import verify_simulator, verify_twilio
from apps.ingest.tasks import enqueue_event

log = structlog.get_logger()
MAX_BODY = 64 * 1024
REJECTED = Counter("webhook_rejected_total", "Webhooks rejected before storage", ["reason"])
ACCEPTED = Counter("webhook_accepted_total", "Webhooks stored", ["provider", "duplicate"])

TWIML_EMPTY = '<?xml version="1.0" encoding="UTF-8"?><Response/>'
STATUS_MAP = {
    "sent": MessageStatus.SENT,
    "delivered": MessageStatus.DELIVERED,
    "read": MessageStatus.READ,
    "failed": MessageStatus.FAILED,
    "undelivered": MessageStatus.FAILED,
}


def _store_and_queue(provider: Provider, event_id: str, payload: dict[str, Any]) -> bool:
    event, created = services.receive(provider, event_id, payload)
    ACCEPTED.labels(provider.value, str(not created)).inc()
    if created:
        try:
            enqueue_event(event.pk)
        except Exception:  # Redis down: the sweeper re-queues from Postgres
            log.exception("enqueue_failed_will_sweep", event_id=event.pk)
    return created


@csrf_exempt
@require_POST
def twilio_whatsapp(request: HttpRequest) -> HttpResponse:
    if len(request.body) > MAX_BODY:
        REJECTED.labels("too_large").inc()
        return HttpResponse(status=413)
    params: dict[str, str] = request.POST.dict()
    url = settings.PUBLIC_BASE_URL.rstrip("/") + request.path
    if not verify_twilio(settings.TWILIO_AUTH_TOKEN, url, params, request.headers.get("X-Twilio-Signature", "")):
        REJECTED.labels("bad_signature").inc()
        return HttpResponse(status=403)
    sid = params.get("MessageSid")
    if not sid:
        return HttpResponse(status=400)
    _store_and_queue(Provider.TWILIO_WHATSAPP, sid, params)
    return HttpResponse(TWIML_EMPTY, content_type="text/xml")


@csrf_exempt
@require_POST
def simulator(request: HttpRequest) -> HttpResponse:
    body = request.body
    if len(body) > MAX_BODY:
        REJECTED.labels("too_large").inc()
        return HttpResponse(status=413)
    if not verify_simulator(
        settings.SIMULATOR_SECRET,
        request.headers.get("X-Sim-Timestamp", ""),
        body,
        request.headers.get("X-Sim-Signature", ""),
    ):
        REJECTED.labels("bad_signature").inc()
        return HttpResponse(status=403)
    try:
        payload = json.loads(body)
        sid = payload["MessageSid"]
    except (ValueError, KeyError):
        return HttpResponse(status=400)
    created = _store_and_queue(Provider.SIMULATOR, sid, payload)
    return JsonResponse({"accepted": True, "duplicate": not created})


@csrf_exempt
@require_POST
def twilio_status(request: HttpRequest) -> HttpResponse:
    params: dict[str, str] = request.POST.dict()
    url = settings.PUBLIC_BASE_URL.rstrip("/") + request.path
    if not verify_twilio(settings.TWILIO_AUTH_TOKEN, url, params, request.headers.get("X-Twilio-Signature", "")):
        REJECTED.labels("bad_signature").inc()
        return HttpResponse(status=403)
    status = STATUS_MAP.get(params.get("MessageStatus", ""))
    if status and params.get("MessageSid"):
        apply_status_callback(params["MessageSid"], status)
    return HttpResponse(status=204)


@csrf_exempt
@require_POST
def simulator_status(request: HttpRequest) -> HttpResponse:
    body = request.body
    if not verify_simulator(
        settings.SIMULATOR_SECRET,
        request.headers.get("X-Sim-Timestamp", ""),
        body,
        request.headers.get("X-Sim-Signature", ""),
    ):
        return HttpResponse(status=403)
    data = json.loads(body)
    status = STATUS_MAP.get(str(data.get("status", "")).lower())
    if status:
        apply_status_callback(data["sid"], status)
    return HttpResponse(status=204)
