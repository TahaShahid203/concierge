"""Generate the animated diagrams from the REAL models, so the docs cannot drift from the code.

python manage.py gen_docs   ->  docs/img/erd.svg  docs/img/flow.svg  docs/img/states.svg  docs/data/schema.json
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from django.apps import apps
from django.core.management.base import BaseCommand

OUT = Path("/docs")  # mounted from ./docs
SKIP_TARGETS = {"Staff", "AuditEntry", "AgencySettings"}  # references to these are omitted to keep the picture readable
COLUMNS = [
    ("People & consent", ["Staff", "Lead", "ConsentEvent", "AuditEntry", "AgencySettings"], "#2f6fed"),
    (
        "Conversations",
        ["Conversation", "Message", "Handoff", "ConversationListing", "StaffInstruction", "ConversationSummary"],
        "#0ea5a4",
    ),
    ("Knowledge base", ["Area", "Listing", "Document", "Chunk"], "#d97706"),
    ("Viewings", ["ViewingRequest", "ViewingOffer", "Viewing", "Booking"], "#7c3aed"),
    (
        "Reliability, audit & staff assistant",
        ["InboundEvent", "AgentRun", "ToolCall", "CRMSyncLog", "StaffChatMessage", "ProposedAction"],
        "#dc2626",
    ),
]
W, ROW, HEAD, GAP_X, GAP_Y, TOP = 210, 15, 28, 70, 28, 70
FONT = "ui-sans-serif,system-ui,-apple-system,Segoe UI,Roboto,sans-serif"


def esc(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


class Command(BaseCommand):
    help = "Generate animated ERD / flow / state diagrams and schema.json from the live models."

    def handle(self, *args: Any, **options: Any) -> None:
        (OUT / "img").mkdir(parents=True, exist_ok=True)
        (OUT / "data").mkdir(parents=True, exist_ok=True)
        models = {
            m.__name__: m
            for m in apps.get_models()
            if m._meta.app_label in {"people", "conversations", "catalog", "viewings", "ingest", "agent", "crm", "core"}
        }
        schema = self._schema(models)
        (OUT / "data" / "schema.json").write_text(json.dumps(schema, indent=2))
        (OUT / "img" / "erd.svg").write_text(self._erd(models))
        (OUT / "img" / "flow.svg").write_text(self._flow())
        (OUT / "img" / "states.svg").write_text(self._states())
        self.stdout.write(f"{len(models)} models, {sum(len(v['relations']) for v in schema.values())} relations")

    # -- schema -----------------------------------------------------------------------------------------
    def _schema(self, models: dict[str, Any]) -> dict[str, Any]:
        out: dict[str, Any] = {}
        for name, model in models.items():
            fields, relations = [], []
            for f in model._meta.get_fields():
                if getattr(f, "auto_created", False) and not f.concrete:
                    continue
                if f.is_relation and (f.many_to_one or f.one_to_one) and f.related_model.__name__ in models:
                    relations.append({"field": f.name, "to": f.related_model.__name__, "nullable": f.null})
                elif f.concrete or f.many_to_many:
                    fields.append(
                        {"name": f.name, "type": type(f).__name__, "pk": bool(getattr(f, "primary_key", False))}
                    )
            out[name] = {
                "app": model._meta.app_label,
                "fields": fields,
                "relations": relations,
                "constraints": [c.name for c in model._meta.constraints],
            }
        return out

    # -- ERD ------------------------------------------------------------------------------------------------
    def _erd(self, models: dict[str, Any]) -> str:
        boxes: dict[str, dict[str, Any]] = {}
        x = 30
        for title, names, color in COLUMNS:
            y = TOP
            for name in names:
                if name not in models:
                    continue
                m = models[name]
                shown = [f for f in m._meta.concrete_fields if f.primary_key or f.is_relation][:7]
                rows = [f"{'🔑 ' if f.primary_key else '→ ' if f.is_relation else ''}{f.name}" for f in shown]
                extra = len(m._meta.concrete_fields) - len(shown)
                if extra > 0:
                    rows.append(f"+ {extra} more fields")
                h = HEAD + ROW * len(rows) + 10
                boxes[name] = {"x": x, "y": y, "h": h, "rows": rows, "color": color, "col": title}
                y += h + GAP_Y
            x += W + GAP_X
        width = x - GAP_X + 30
        height = max(b["y"] + b["h"] for b in boxes.values()) + 40
        parts = [
            f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" viewBox="0 0 {width} {height}" '
            f'width="100%" role="img" aria-label="Concierge entity relationship diagram" font-family="{FONT}">',
            '<defs><filter id="glow" x="-50%" y="-50%" width="200%" height="200%"><feGaussianBlur stdDeviation="2.2" result="b"/>'
            '<feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge></filter></defs>',
            "<style>.t{fill:#fff;stroke:#cbd5e1;stroke-width:1.2}.n{font-size:13px;font-weight:700;fill:#fff}.r{font-size:10.5px;fill:#334155}"
            ".l{fill:none;stroke:#94a3b8;stroke-width:1;opacity:.55}.col{font-size:12px;font-weight:700;fill:#64748b;letter-spacing:.06em}"
            "@media (prefers-color-scheme:dark){.t{fill:#0f172a;stroke:#334155}.r{fill:#cbd5e1}.l{stroke:#64748b}.col{fill:#94a3b8}}"
            "@media (prefers-reduced-motion:reduce){.light{display:none}}</style>",
        ]
        xcol = 30
        for title, _, _ in COLUMNS:
            parts.append(f'<text class="col" x="{xcol}" y="40">{esc(title.upper())}</text>')
            xcol += W + GAP_X
        paths: list[str] = []
        lights: list[str] = []
        idx = 0
        for name, m in models.items():
            if name not in boxes:
                continue
            for f in m._meta.concrete_fields:
                if not f.is_relation or not f.related_model:
                    continue
                target = f.related_model.__name__
                if target not in boxes or target == name or target in SKIP_TARGETS:
                    continue
                a, b = boxes[name], boxes[target]
                right = b["x"] > a["x"]
                same_col = b["x"] == a["x"]
                x1 = a["x"] + (W if right else 0) if not same_col else a["x"] + W
                x2 = b["x"] + (0 if right else W) if not same_col else b["x"] + W
                y1, y2 = a["y"] + HEAD / 2, b["y"] + HEAD / 2
                bend = 60 if same_col else abs(x2 - x1) / 2
                c1 = x1 + (bend if (right or same_col) else -bend)
                c2 = x2 + (-bend if right else bend)
                d = f"M{x1:.0f},{y1:.0f} C{c1:.0f},{y1:.0f} {c2:.0f},{y2:.0f} {x2:.0f},{y2:.0f}"
                pid = f"p{idx}"
                paths.append(f'<path id="{pid}" class="l" data-from="{name}" data-to="{target}" d="{d}"/>')
                color = a["color"]
                dur = 3.2 + (idx % 7) * 0.45
                lights.append(
                    f'<circle class="light" r="3.2" fill="{color}" filter="url(#glow)" data-from="{name}" data-to="{target}">'
                    f'<animateMotion dur="{dur:.1f}s" begin="{(idx % 9) * 0.35:.2f}s" repeatCount="indefinite"><mpath xlink:href="#{pid}"/></animateMotion></circle>'
                )
                idx += 1
        parts += paths
        for name, b in boxes.items():
            parts.append(
                f'<g class="tbl" data-name="{name}"><rect class="t" x="{b["x"]}" y="{b["y"]}" width="{W}" height="{b["h"]}" rx="8"/>'
                f'<rect x="{b["x"]}" y="{b["y"]}" width="{W}" height="{HEAD}" rx="8" fill="{b["color"]}"/>'
                f'<text class="n" x="{b["x"] + 10}" y="{b["y"] + 18}">{name}</text>'
            )
            for i, row in enumerate(b["rows"]):
                parts.append(f'<text class="r" x="{b["x"] + 10}" y="{b["y"] + HEAD + 14 + i * ROW}">{esc(row)}</text>')
            parts.append("</g>")
        parts += lights
        parts.append(
            f'<text class="r" x="30" y="{height - 12}">Generated from the Django models. Lights travel along foreign keys (references to Staff / audit / settings omitted for clarity).</text>'
        )
        parts.append("</svg>")
        return "".join(parts)

    # -- message flow -----------------------------------------------------------------------------------------
    def _flow(self) -> str:
        w, h = 170, 64
        nodes = {
            "Phone": ("Lead (WhatsApp)", 30, 220, "#16a34a", "the lead's phone"),
            "Edge": ("Edge", 260, 60, "#2f6fed", "verify + store receipt"),
            "PG": ("Postgres", 490, 60, "#0f766e", "source of truth"),
            "Q": ("Queue (Redis)", 720, 60, "#dc2626", "only delivers"),
            "Ing": ("Ingest worker", 720, 220, "#7c3aed", "gate rules, store message"),
            "Turn": ("Turn worker", 490, 220, "#d97706", "quiet period, lease, batch"),
            "Agent": ("Agent", 260, 220, "#d97706", "intents, tools, verify"),
            "Tools": ("Tools + harness", 260, 380, "#0ea5a4", "validated, least privilege"),
            "Send": ("Send worker", 490, 380, "#7c3aed", "opt-out, 24 h rule, pacing"),
            "Inbox": ("Staff inbox", 720, 380, "#2f6fed", "WebSocket live updates"),
        }
        # (path, colour node, badge x, badge y, step text)
        edges = [
            ("M115,220 C115,92 180,92 260,92", "Phone", 150, 120, "The lead texts; a signed webhook reaches the edge"),
            ("M430,92 L490,92", "Edge", 460, 80, "The receipt is stored in Postgres (a duplicate id is ignored)"),
            (
                "M345,60 C345,8 805,8 805,60",
                "Edge",
                575,
                22,
                "The job is queued; if Redis is down, a sweeper re-queues it from Postgres",
            ),
            (
                "M805,124 L805,220",
                "Q",
                805,
                172,
                "The ingest worker applies gate rules: opt-out, human takeover, media, flood",
            ),
            ("M720,252 L660,252", "Ing", 690, 240, "Debounce: wait a few seconds, take a lease, batch the messages"),
            ("M490,252 L430,252", "Turn", 460, 240, "One agent turn runs on the whole batch"),
            ("M345,284 L345,380", "Agent", 345, 332, "The model declares intents, then calls validated tools"),
            ("M430,412 L490,412", "Tools", 460, 400, "Verify checks facts and intents; the reply is committed"),
            ("M575,444 C575,540 115,540 115,284", "Send", 345, 528, "The send worker delivers it, ordered and paced"),
            ("M660,412 L720,412", "Send", 690, 400, "Staff see everything live over WebSocket"),
        ]
        parts = [
            '<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" viewBox="0 0 940 760" width="100%" role="img" '
            f'aria-label="Message flow through Concierge" font-family="{FONT}">',
            '<defs><filter id="g" x="-50%" y="-50%" width="200%" height="200%"><feGaussianBlur stdDeviation="2.4" result="b"/><feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge></filter></defs>',
            "<style>.b{fill:#fff;stroke:#cbd5e1;stroke-width:1.3}.h{font-size:14px;font-weight:700;fill:#0f172a}.s{font-size:11px;fill:#475569}.e{fill:none;stroke:#94a3b8;stroke-width:1.6;stroke-dasharray:5 5}"
            ".bd{fill:#2f6fed}.bn{font-size:11px;font-weight:700;fill:#fff}.lg{font-size:12.5px;fill:#334155}"
            "@media (prefers-color-scheme:dark){.b{fill:#0f172a;stroke:#334155}.h{fill:#f1f5f9}.s{fill:#94a3b8}.lg{fill:#cbd5e1}}@media (prefers-reduced-motion:reduce){.light{display:none}}</style>",
        ]
        for i, (d, owner, _bx, _by, _) in enumerate(edges):
            color = nodes[owner][3]
            parts.append(f'<path id="f{i}" class="e" d="{d}"/>')
            parts.append(
                f'<circle class="light" r="4.6" fill="{color}" filter="url(#g)"><animateMotion dur="{2.6 + (i % 4) * 0.5:.1f}s" begin="{i * 0.4:.1f}s" repeatCount="indefinite"><mpath xlink:href="#f{i}"/></animateMotion></circle>'
            )
        for _, (name, x, y, color, sub) in nodes.items():
            parts.append(
                f'<g><rect class="b" x="{x}" y="{y}" width="{w}" height="{h}" rx="10"/><rect x="{x}" y="{y}" width="6" height="{h}" rx="3" fill="{color}"/>'
                f'<text class="h" x="{x + 16}" y="{y + 27}">{esc(name)}</text><text class="s" x="{x + 16}" y="{y + 46}">{esc(sub)}</text></g>'
            )
        for i, (_, _, bx, by, _) in enumerate(edges):
            parts.append(
                f'<g><circle class="bd" cx="{bx}" cy="{by}" r="11"/><text class="bn" x="{bx}" y="{by + 4}" text-anchor="middle">{i + 1}</text></g>'
            )
        for i, (_, _, _, _, text) in enumerate(edges):
            parts.append(
                f'<text class="lg" x="30" y="{590 + i * 16.5:.0f}"><tspan font-weight="700">{i + 1}.</tspan> {esc(text)}</text>'
            )
        parts.append("</svg>")
        return "".join(parts)

    # -- state machines -----------------------------------------------------------------------------------------
    def _states(self) -> str:
        w, h, y0 = 190, 48, 130
        main = [("AWAITING_STAFF", 30), ("OFFERS_SENT", 290), ("AWAITING_CONFIRM", 550), ("CONFIRMED", 810)]
        parts = [
            '<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" viewBox="0 0 1040 520" width="100%" role="img" '
            f'aria-label="Viewing request state machine" font-family="{FONT}">',
            '<defs><marker id="ar" markerWidth="9" markerHeight="9" refX="8" refY="4.5" orient="auto"><path d="M0,0 L9,4.5 L0,9 z" fill="#94a3b8"/></marker>'
            '<filter id="g2" x="-50%" y="-50%" width="200%" height="200%"><feGaussianBlur stdDeviation="2.2" result="b"/><feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge></filter></defs>',
            "<style>.b{fill:#fff;stroke-width:2}.h{font-size:12.5px;font-weight:700;fill:#0f172a}.s{font-size:11px;fill:#475569}.e{fill:none;stroke:#94a3b8;stroke-width:1.8;marker-end:url(#ar)}"
            ".f{stroke-dasharray:4 5;opacity:.45}.lb{font-size:11.5px;fill:#2559c4;font-weight:600;stroke:#fff;stroke-width:5;paint-order:stroke}.bk{stroke:#d97706}"
            "@media (prefers-color-scheme:dark){.b{fill:#0f172a}.h{fill:#f1f5f9}.s{fill:#94a3b8}.lb{fill:#93c5fd;stroke:#0b1220}}@media (prefers-reduced-motion:reduce){.light{display:none}}</style>",
        ]
        c, b = y0 + 24, y0 + 48
        paths = [
            (f"M220,{c} L290,{c}", "e", "#2f6fed", 255, y0 - 12, "staff offers times"),
            (f"M480,{c} L550,{c}", "e", "#2f6fed", 515, y0 - 12, "lead picks a time"),
            (f"M740,{c} L810,{c}", "e", "#16a34a", 775, y0 - 12, "lead says yes"),
            (
                f"M385,{b} C385,{b + 70} 125,{b + 70} 125,{b}",
                "e bk",
                "#d97706",
                255,
                b + 62,
                "none work: back to staff",
            ),
            (
                f"M645,{b} C645,{b + 120} 125,{b + 120} 125,{b}",
                "e bk",
                "#d97706",
                385,
                b + 105,
                "time taken meanwhile: back to staff",
            ),
        ]
        for x in (125, 385, 645, 905):
            parts.append(
                f'<path class="e f" d="M{x},{b} L{x if x != 125 else 300},{y0 + 250}"/>'
                if x == 125
                else f'<path class="e f" d="M{x},{b} L{x - (x - 525) * 0.5:.0f},{y0 + 250}"/>'
            )
        for i, (d, cls, color, lx, ly, label) in enumerate(paths):
            parts.append(f'<path id="t{i}" class="{cls}" d="{d}"/>')
            parts.append(
                f'<circle class="light" r="4.4" fill="{color}" filter="url(#g2)"><animateMotion dur="{2.6 + i * 0.4:.1f}s" begin="{i * 0.5:.1f}s" repeatCount="indefinite"><mpath xlink:href="#t{i}"/></animateMotion></circle>'
            )
            parts.append(f'<text class="lb" x="{lx}" y="{ly}" text-anchor="middle">{label}</text>')
        parts.append(
            f'<g><rect class="b" x="285" y="{y0 + 252}" width="480" height="52" rx="26" stroke="#64748b"/><text class="h" x="525" y="{y0 + 275}" text-anchor="middle">EXPIRED or CANCELLED</text>'
            f'<text class="s" x="525" y="{y0 + 292}" text-anchor="middle">no reply in time, or either side cancels (terminal)</text></g>'
        )
        for name, x in main:
            color = "#16a34a" if name == "CONFIRMED" else "#2f6fed"
            parts.append(
                f'<g><rect class="b" x="{x}" y="{y0}" width="{w}" height="{h}" rx="24" stroke="{color}"/><text class="h" x="{x + w / 2}" y="{y0 + 29}" text-anchor="middle">{name}</text></g>'
            )
        notes = [
            "Confirmation times out after 24 h and an offers-sent request after 72 h. One reminder goes out after 4 h.",
            "A booking is only ever created by this state machine, after a classifier-checked YES. The model has no booking tool.",
        ]
        for i, n in enumerate(notes):
            parts.append(f'<text class="s" x="30" y="{y0 + 335 + i * 18}">{n}</text>')
        parts.append("</svg>")
        return "".join(parts)
