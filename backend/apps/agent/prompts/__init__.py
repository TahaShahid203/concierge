"""Prompts are versioned files, rendered by one function. A CI test fails when a file changes
without a version bump (see PROMPTS_LOCK.json and `manage.py prompt_lock`)."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path

PROMPT_DIR = Path(__file__).parent
LOCK_FILE = PROMPT_DIR / "PROMPTS_LOCK.json"


@dataclass(frozen=True)
class Prompt:
    name: str
    version: int
    text: str


def load(name: str) -> Prompt:
    raw = (PROMPT_DIR / f"{name}.md").read_text()
    header, _, body = raw.partition("\n\n")
    return Prompt(name, int(header.split(":")[1].strip()), body.strip())


def render(name: str, **variables: str) -> Prompt:
    prompt = load(name)
    return Prompt(name, prompt.version, prompt.text.format(**variables))


def current_hashes() -> dict[str, dict[str, object]]:
    out: dict[str, dict[str, object]] = {}
    for path in sorted(PROMPT_DIR.glob("*.md")):
        out[path.stem] = {"version": load(path.stem).version, "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
    return out


def write_lock() -> None:
    LOCK_FILE.write_text(json.dumps(current_hashes(), indent=2, sort_keys=True) + "\n")
