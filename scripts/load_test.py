#!/usr/bin/env python3
"""Load test against a running stack: N leads send signed webhooks; we measure edge ack latency, then read
reply timings straight from the database (polling the API would distort the test).

With the rule-based stand-in model this measures OUR overhead (edge, queues, workers, database, send path),
not any model provider's speed. Usage: load_test.py [leads] [concurrency]"""

from __future__ import annotations

import hashlib
import hmac
import json
import subprocess
import sys
import threading
import time
import urllib.request
import uuid

BASE = "http://localhost:8000"
SECRET = "dev-simulator-secret"
LEADS = int(sys.argv[1]) if len(sys.argv) > 1 else 40
CONCURRENCY = int(sys.argv[2]) if len(sys.argv) > 2 else 20
RUN = str(uuid.uuid4().int)[:6]

acks: list[float] = []
lock = threading.Lock()


def signed_post(payload: dict) -> float:
    raw = json.dumps(payload).encode()
    ts = str(time.time())
    sig = hmac.new(SECRET.encode(), ts.encode() + b"." + raw, hashlib.sha256).hexdigest()
    request = urllib.request.Request(
        BASE + "/webhooks/simulator/", data=raw,
        headers={"Content-Type": "application/json", "X-Sim-Timestamp": ts, "X-Sim-Signature": sig},
    )
    started = time.perf_counter()
    urllib.request.urlopen(request, timeout=60).read()
    return time.perf_counter() - started


def lead_flow(i: int) -> None:
    phone = f"+1415{RUN[:3]}{i:04d}"  # 11 digits after +, unique per lead
    ack = signed_post({
        "MessageSid": f"LT{RUN}-{i}", "From": f"whatsapp:{phone}",
        "Body": f"Hi, looking for a 2 bed apartment under 400k, lead {i}", "ProfileName": f"Load{i}",
    })
    with lock:
        acks.append(ack)


def pct(values: list[float], q: float) -> float:
    ordered = sorted(values)
    return ordered[min(int(len(ordered) * q), len(ordered) - 1)]


def report() -> dict:
    out = subprocess.run(
        ["docker", "compose", "exec", "-T", "web", "python", "manage.py", "load_report", f"LT{RUN}-"],
        capture_output=True, text=True, check=True,
    ).stdout.strip().splitlines()[-1]
    return json.loads(out)


started = time.perf_counter()
threads: list[threading.Thread] = []
for i in range(LEADS):
    while sum(t.is_alive() for t in threads) >= CONCURRENCY:
        time.sleep(0.02)
    t = threading.Thread(target=lead_flow, args=(i,))
    t.start()
    threads.append(t)
for t in threads:
    t.join()
sent_in = time.perf_counter() - started

result: dict = {}
deadline = time.time() + 240
while time.time() < deadline:
    result = report()
    if result["delivered_by_send_worker"] >= LEADS:
        break
    time.sleep(3)

print(f"leads={LEADS} concurrency={CONCURRENCY} all_sent_in={sent_in:.1f}s")
print(f"edge ack      p50={pct(acks, .5)*1000:.0f}ms  p95={pct(acks, .95)*1000:.0f}ms  p99={pct(acks, .99)*1000:.0f}ms  max={max(acks)*1000:.0f}ms")
print(f"replies: answered={result['answered']}/{LEADS} delivered={result['delivered_by_send_worker']}  "
      f"ready p50={result['reply_ready_p50_s']}s p95={result['p95_s']}s max={result['max_s']}s")
print("(reply-ready = inbound stored -> reply committed; includes the 3 s quiet period; the send worker adds a 1-4 s pacing delay)")
sys.exit(0 if result["delivered_by_send_worker"] >= LEADS else f"FAIL: only {result['delivered_by_send_worker']}/{LEADS} replies delivered")
