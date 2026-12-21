from __future__ import annotations

from django.conf import settings

from apps.agent.llm.base import LLMClient

_override: LLMClient | None = None


def set_client_for_tests(client: LLMClient | None) -> None:
    global _override
    _override = client


def get_llm() -> LLMClient:
    if _override is not None:
        return _override
    provider = settings.LLM_PROVIDER
    if provider == "OPENROUTER":
        from apps.agent.llm.openrouter import OpenRouterClient

        return OpenRouterClient()
    if provider == "ANTHROPIC":
        from apps.agent.llm.anthropic import AnthropicClient

        return AnthropicClient()
    from apps.agent.llm.heuristic import HeuristicLLM

    return HeuristicLLM()
