"""Provider-neutral LLM interface. The deterministic fake is the default; no model is required."""

from __future__ import annotations

from typing import Protocol


class LLMClient(Protocol):
    name: str

    async def complete(self, *, system: str, user: str) -> str: ...
