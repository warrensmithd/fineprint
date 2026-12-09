"""LLM providers behind one small interface. `mock` needs no key and no network."""
from __future__ import annotations

import json
import os
from typing import Protocol


class LLM(Protocol):
    name: str

    def complete(self, system: str, user: str) -> str: ...


class AnthropicLLM:
    name = "anthropic"

    def __init__(self, model: str | None = None):
        import anthropic  # optional dependency

        self.client = anthropic.Anthropic()
        self.model = model or os.getenv("ANTHROPIC_MODEL", "claude-sonnet-5-5")

    def complete(self, system: str, user: str) -> str:
        msg = self.client.messages.create(model=self.model, max_tokens=4000, system=system,
                                          messages=[{"role": "user", "content": user}])
        return "".join(b.text for b in msg.content if getattr(b, "type", "") == "text").strip()


class MockLLM:
    """Deterministic stand-in. For extraction it reads the table with the reference reader,
    so it is always right; mistakes for demos and tests come from `extract.simulate`."""

    name = "mock"

    def complete(self, system: str, user: str) -> str:
        from .sheet import reference_rows

        start, end = user.find("<sheet>"), user.find("</sheet>")
        if start >= 0 and end > start:
            rows = reference_rows(user[start + 7:end])
            return json.dumps([{"name": r.name, "cas": r.cas, "concentration": r.concentration, "quote": r.quote}
                               for r in rows], ensure_ascii=False)
        return "[]"


def get_llm(provider: str | None = None) -> LLM:
    provider = (provider or os.getenv("FINEPRINT_PROVIDER", "mock")).lower()
    if provider == "anthropic":
        return AnthropicLLM()
    return MockLLM()
