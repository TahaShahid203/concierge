#!/usr/bin/env python3
"""Live end-to-end smoke test against a running stack (`make up`). Stdlib only.

Journey: lead texts in (signed webhook) -> bot searches -> lead asks to visit -> staff offer times from
the inbox API -> lead picks one -> code-written confirmation -> lead says yes -> booking exists.
"""

from __future__ import annotations

import http.cookiejar
import json
import sys
import time
import urllib.parse
import urllib.request
import uuid
from datetime import datetime, timedelta, timezone

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8000"
PHONE = "+1415555" + str(uuid.uuid4().int)[:4]
jar = http.cookiejar.CookieJar()
opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))


def call(path: str, body: dict | None = None, method: str | None = None, csrf: bool = True) -> dict | list:
    data = json.dumps(body).encode() if body is not None else None
    headers = {"Content-Type": "application/json"}
    token = next((c.value for c in jar if c.name == "csrftoken"), "")
    if token and csrf:
        headers["X-CSRFToken"] = token
    request = urllib.request.Request(BASE + path, data=data, headers=headers, method=method or ("POST" if body is not None else "GET"))
    with opener.open(request, timeout=30) as response:
        raw = response.read()
        return json.loads(raw) if raw else {}


def say(text: str) -> None:
    call("/api/sim/send/", {"phone": PHONE, "text": text, "profile_name": "Smoke Tester"})


def history() -> list[dict]:
    return call("/api/sim/history/?phone=" + urllib.parse.quote(PHONE))  # type: ignore[return-value]


def wait_for(predicate, what: str, timeout: float = 40) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        if predicate():
            print(f"  ok: {what}")
            return
        time.sleep(1)
    sys.exit(f"FAILED waiting for: {what}\n" + "\n".join(f"  {m['direction']} {m['body'][:100]!r}" for m in history()))


def bot_said(fragment: str) -> bool:
    return any(m["direction"] == "OUTBOUND" and fragment in m["body"] for m in history())


print(f"Smoke test against {BASE} as {PHONE}")
call("/api/auth/csrf/")
call("/api/auth/login/", {"email": "sara@maple.test", "password": "demo1234"})

say("Hi, I'm Dana. Looking for a 2 bed apartment under 400k")
wait_for(lambda: bot_said("Here is what I found"), "bot answers the search")
wait_for(lambda: any(m["direction"] == "OUTBOUND" and m["status"] in {"SENT", "DELIVERED", "READ"} for m in history()), "replies are delivered by the send worker")

say("When can I visit L1?")
wait_for(lambda: bot_said("asked our team"), "bot says it is checking with the team")
conversations = call("/api/conversations/?queue=needs_input&q=" + urllib.parse.quote(PHONE))["results"]  # type: ignore[index]
assert conversations, "the viewing request should appear in 'Needs your input'"
detail = call(f"/api/conversations/{conversations[0]['id']}/")
request_id = detail["viewing_requests"][0]["id"]  # type: ignore[index]
print("  ok: request is in the staff queue")

import random

# a random free slot, so the script can be re-run (earlier runs book real slots and the host cannot be in two places)
start = (datetime.now(timezone.utc) + timedelta(days=random.randint(5, 300))).replace(hour=random.randint(8, 15), minute=0, second=0, microsecond=0)
slots = [{"starts_at": (start + timedelta(hours=h)).isoformat(), "ends_at": (start + timedelta(hours=h, minutes=30)).isoformat()} for h in (0, 3)]
call(f"/api/viewing-requests/{request_id}/offer/", {"slots": slots})
wait_for(lambda: bot_said("Which works for you?"), "staff offer is relayed to the lead")

say("the second one please")
wait_for(lambda: bot_said("Reply YES to confirm"), "code-written confirmation names listing and time")
say("yes sounds good")
wait_for(lambda: bot_said("You're booked"), "booking is confirmed")
final = call(f"/api/viewing-requests/{request_id}/")
assert final["status"] == "CONFIRMED", final["status"]  # type: ignore[index]
print("PASS: lead -> bot -> staff -> booking, end to end over real HTTP, real workers and real Postgres")
