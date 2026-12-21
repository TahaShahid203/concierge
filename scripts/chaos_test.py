#!/usr/bin/env python3
"""Chaos test against a running stack (`docker compose up`): messages are acknowledged, then we break things
mid-flight and assert that NOTHING is lost.

Phases
  1. 30 leads send a message and are acknowledged (stored in Postgres).
  2. kill -9 the turns and ingest workers, restart Redis, restart Postgres.
  3. Restart workers. Every acknowledged message must still end up answered.
  4. Redis DOWN while messages arrive: the edge still stores them; the sweeper re-queues from Postgres.
Duplicate replies are allowed (at-least-once sending is a deliberate trade-off) and are counted.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import subprocess
import sys
import time
import urllib.request
import uuid

SECRET = "dev-simulator-secret"
RUN = str(uuid.uuid4().int)[:3]


def sh(*cmd: str) -> str:
    return subprocess.run(cmd, capture_output=True, text=True).stdout.strip()


def compose(*args: str) -> str:
    return sh("docker", "compose", *args)


def post(sid: str, phone: str, body: str) -> bool:
    raw = json.dumps({"MessageSid": sid, "From": f"whatsapp:{phone}", "Body": body, "ProfileName": "Chaos"}).encode()
    ts = str(time.time())
    sig = hmac.new(SECRET.encode(), ts.encode() + b"." + raw, hashlib.sha256).hexdigest()
    request = urllib.request.Request("http://localhost:8000/webhooks/simulator/", data=raw,
                                     headers={"Content-Type": "application/json", "X-Sim-Timestamp": ts, "X-Sim-Signature": sig})
    try:
        return urllib.request.urlopen(request, timeout=30).status == 200
    except Exception:
        return False


def report(prefix: str) -> dict:
    out = compose("exec", "-T", "web", "python", "manage.py", "load_report", prefix).splitlines()
    return json.loads(out[-1]) if out else {}


def wait_ready() -> None:
    for _ in range(60):
        try:
            if urllib.request.urlopen("http://localhost:8000/healthz", timeout=3).status == 200:
                return
        except Exception:
            time.sleep(3)
    sys.exit("web did not come back")


def wait_answered(prefix: str, expected: int, timeout: int = 240) -> dict:
    deadline = time.time() + timeout
    result: dict = {}
    while time.time() < deadline:
        time.sleep(5)
        try:
            result = report(prefix)
        except Exception:
            continue
        if result.get("answered", 0) >= expected:
            return result
    return result


# --- phase 1+2+3: kill workers, restart Redis and Postgres mid-flight -------------------------------------
N = 30
p1 = f"CHA{RUN}A-"
acked = sum(post(f"{p1}{i}", f"+1415{RUN}{i:04d}", f"Hi, looking for a 2 bed under 400k #{i}") for i in range(N))
print(f"phase 1: {acked}/{N} messages acknowledged by the edge")
compose("kill", "-s", "KILL", "worker-turns", "worker-ingest")
compose("restart", "redis")
compose("restart", "db")
print("phase 2: killed turns+ingest workers with SIGKILL, restarted Redis and Postgres")
time.sleep(8)
compose("up", "-d", "worker-turns", "worker-ingest", "web")
wait_ready()
result = wait_answered(p1, acked)
print(f"phase 3: after recovery answered={result.get('answered')}/{acked} delivered={result.get('delivered_by_send_worker')}")
ok1 = result.get("answered", 0) >= acked

# --- phase 4: Redis down while messages arrive ---------------------------------------------------------
p2 = f"CHA{RUN}B-"
compose("stop", "redis")
time.sleep(2)
t0 = time.time()
acked2 = sum(post(f"{p2}{i}", f"+1416{RUN}{i:04d}", "Hello, any 2 bed apartments under 400k?") for i in range(10))
print(f"phase 4: Redis down; edge acknowledged {acked2}/10 in {time.time() - t0:.1f}s (receipts are stored in Postgres)")
compose("start", "redis")
time.sleep(8)
result2 = wait_answered(p2, acked2, timeout=300)
print(f"         Redis back; the sweeper re-queued from Postgres: answered={result2.get('answered')}/{acked2}")
ok2 = acked2 == 10 and result2.get("answered", 0) >= acked2

dupes = compose("exec", "-T", "web", "python", "manage.py", "shell", "-c",
                "from apps.conversations.models import Message\nfrom django.db.models import Count\n"
                f"print(Message.objects.filter(conversation__lead__phone_number__startswith='+1415{RUN}', direction='OUTBOUND').values('conversation','body').annotate(n=Count('id')).filter(n__gt=1).count())")
print(f"duplicate replies (allowed, at-least-once): {dupes.splitlines()[-1] if dupes else '?'}")
if ok1 and ok2:
    print("PASS: no acknowledged message was lost across SIGKILL, Redis restart, Postgres restart and a Redis outage")
    sys.exit(0)
sys.exit("FAIL: some acknowledged messages were not answered")
