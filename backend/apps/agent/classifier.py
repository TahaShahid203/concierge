"""Narrow confirmation classifier: its own tiny prompt, its own model setting, its own eval set.
It sees ONLY the one pending confirmation and the lead's message, never the conversation."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass

from django.conf import settings

from apps.agent import prompts
from apps.agent.llm.base import LLMClient, LLMRequest

ACCEPTS, DOES_NOT_ACCEPT, UNCERTAIN = "ACCEPTS", "DOES_NOT_ACCEPT", "UNCERTAIN"


@dataclass(frozen=True)
class Classification:
    decision: str
    quote: str


def classify_confirmation(client: LLMClient, confirmation_text: str, lead_message: str) -> Classification:
    system = prompts.render("classifier", confirmation=confirmation_text).text
    response = client.complete(
        LLMRequest(
            system=system,
            model=settings.CLASSIFIER_MODEL,
            temperature=0.0,
            max_tokens=120,
            messages=[{"role": "user", "content": f"<lead_message>{lead_message}</lead_message>"}],
        )
    )
    return parse(response.text)


def parse(text: str) -> Classification:
    match = re.search(r"\{.*\}", text, re.DOTALL)
    if not match:
        return Classification(UNCERTAIN, "")
    try:
        data = json.loads(match.group(0))
    except ValueError:
        return Classification(UNCERTAIN, "")
    decision = str(data.get("decision", UNCERTAIN)).upper()
    if decision not in {ACCEPTS, DOES_NOT_ACCEPT, UNCERTAIN}:
        decision = UNCERTAIN
    return Classification(decision, str(data.get("quote", "")))
