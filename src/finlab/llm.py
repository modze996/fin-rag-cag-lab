"""Thin LLM layer. Keys come from the environment (ANTHROPIC_API_KEY), never from files in this repository.
`Stub` makes tests and dry runs work offline. CAG uses prompt caching: the corpus goes into a cached system block, so repeated questions
pay the cache-read price instead of the full input price."""
import os
import time
from dataclasses import dataclass, field

DEFAULT_MODEL = os.environ.get("FINLAB_MODEL", "claude-haiku-5-5")
JUDGE_MODEL = os.environ.get("FINLAB_JUDGE_MODEL", "claude-sonnet-5-5")

@dataclass
class Reply:
    text: str
    latency_s: float = 0.0
    usage: dict = field(default_factory=dict)   # input_tokens, output_tokens, cache_creation_input_tokens, cache_read_input_tokens

class Anthropic:
    def __init__(self, model: str = DEFAULT_MODEL):
        try:
            import anthropic
        except ImportError as e:   # pragma: no cover
            raise SystemExit("Install the LLM extra: pip install -e '.[llm]' and set ANTHROPIC_API_KEY") from e
        self.client, self.model = anthropic.Anthropic(), model

    def ask(self, system: str, user: str, cached_context: str | None = None, max_tokens: int = 700) -> Reply:
        blocks = [{"type": "text", "text": system}]
        if cached_context:
            blocks.append({"type": "text", "text": cached_context, "cache_control": {"type": "ephemeral"}})
        t = time.perf_counter()
        r = self.client.messages.create(model=self.model, max_tokens=max_tokens, system=blocks, messages=[{"role": "user", "content": user}])
        u = r.usage
        usage = {k: getattr(u, k, 0) or 0 for k in ("input_tokens", "output_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")}
        return Reply("".join(b.text for b in r.content if b.type == "text"), time.perf_counter() - t, usage)

class Stub:
    """Deterministic offline model: cites the first context id it sees, otherwise abstains."""
    def __init__(self, abstain: bool = False):
        self.abstain = abstain

    def ask(self, system: str, user: str, cached_context: str | None = None, max_tokens: int = 700) -> Reply:
        import re
        ctx = (cached_context or "") + user
        ids = re.findall(r"^\[([A-Za-z0-9_.:#-]+)\]", ctx, re.M)
        text = "NOT FOUND IN SOURCES" if self.abstain or not ids else f"Stub answer based on [{ids[0]}]."
        return Reply(text, 0.0, {"input_tokens": len(ctx) // 4, "output_tokens": 12, "cache_creation_input_tokens": 0, "cache_read_input_tokens": 0})

# USD per million tokens. Check the provider's current price list and set these before trusting any cost figure.
PRICES = {"input": 1.0, "output": 5.0, "cache_write": 1.25, "cache_read": 0.10}

def cost_usd(u: dict, prices: dict = PRICES) -> float:
    return (u.get("input_tokens", 0) * prices["input"] + u.get("output_tokens", 0) * prices["output"]
            + u.get("cache_creation_input_tokens", 0) * prices["cache_write"] + u.get("cache_read_input_tokens", 0) * prices["cache_read"]) / 1e6
