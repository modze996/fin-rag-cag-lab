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

class ClaudeCLI:
    """Uses the local `claude` command (your Claude Code login) instead of an API key. No tools, no file access.
    The command reports real token usage including cache reads and the cost in USD, so no price table is needed.
    The stable context is appended to the system prompt, so later calls read it from the prompt cache."""
    def __init__(self, model: str = "haiku"):
        self.model = model

    def ask(self, system: str, user: str, cached_context: str | None = None, max_tokens: int = 700) -> Reply:
        import json
        import subprocess
        # The CLI marks the system prompt as cacheable, the user turn changes every call, so the stable corpus goes into the system prompt.
        # (the argv limit is about 128 KB, so a long corpus goes through a temporary file via --append-system-prompt-file if available)
        prompt = user
        extra = []
        tmp = None
        if cached_context:
            import tempfile
            tmp = tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False)
            tmp.write(cached_context); tmp.close()
            extra = ["--append-system-prompt-file", tmp.name]
        t = time.perf_counter()
        r = subprocess.run(["claude", "-p", "--model", self.model, "--tools", "", "--output-format", "json", "--system-prompt", system, *extra],
                           input=prompt, capture_output=True, text=True, timeout=600)
        if tmp:
            import os
            os.unlink(tmp.name)
        try:
            d = json.loads(r.stdout)
        except json.JSONDecodeError as e:
            raise RuntimeError(f"claude CLI failed: {(r.stderr or r.stdout)[-300:]}") from e
        if d.get("is_error"):
            raise RuntimeError(f"claude CLI error: {str(d.get('result'))[:300]}")
        u = d.get("usage", {})
        usage = {k: u.get(k, 0) or 0 for k in ("input_tokens", "output_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")}
        usage["cost_usd"] = d.get("total_cost_usd", 0.0)
        return Reply(d.get("result", ""), time.perf_counter() - t, usage)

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
    if "cost_usd" in u:
        return float(u["cost_usd"])   # reported by the backend, preferred over the price table
    return (u.get("input_tokens", 0) * prices["input"] + u.get("output_tokens", 0) * prices["output"]
            + u.get("cache_creation_input_tokens", 0) * prices["cache_write"] + u.get("cache_read_input_tokens", 0) * prices["cache_read"]) / 1e6
