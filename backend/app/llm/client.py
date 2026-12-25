"""Deterministic fake LLM (default). It never calls a network and never returns executable instructions.

Untrusted content is passed to models only inside explicit delimiters, and the fake simply
summarises the structured facts it is given, so tests can assert exact outputs.
FEATURE_AZURE_OPENAI_CHAT selects the Azure OpenAI chat adapter instead.
"""

from __future__ import annotations

import re

from app.core.config import get_settings
from app.core.features import Features, get_features
from app.llm import LLMClient

_FACT = re.compile(r"^FACT:\s*(.+)$", re.MULTILINE)


class FakeLLMClient:
    name = "fake-deterministic-llm"

    async def complete(self, *, system: str, user: str) -> str:
        facts = _FACT.findall(user)
        if not facts:
            return "No structured facts were supplied; no conclusion drawn."
        joined = " ".join(f.strip().rstrip(".") + "." for f in facts[:5])
        return f"Summary (deterministic): {joined}"


def get_llm(features: Features | None = None) -> LLMClient:
    features = features or get_features()
    if features.azure_openai_chat:
        from app.llm.azure_chat import AzureOpenAIChat

        settings = get_settings()
        return AzureOpenAIChat(  # type: ignore[return-value]
            endpoint=settings.azure_openai_endpoint or "",
            api_key=settings.azure_openai_api_key or "",
            deployment=settings.azure_openai_chat_deployment,
        )
    return FakeLLMClient()
