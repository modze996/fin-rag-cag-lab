"""HTTP service and MCP tool around one pipeline.
  GET  /health            liveness
  GET  /metrics           Prometheus text format: request counts, latency histogram, tokens, cost
  POST /ask               {"question": "...", "pipeline": "hybrid"} -> answer with cited sources
Configuration through environment variables: FINLAB_PIPELINE (default hybrid), FINLAB_BACKEND (stub | api | cli, default stub),
FINLAB_MODEL. With OTEL_EXPORTER_OTLP_ENDPOINT set and the opentelemetry packages installed, every request becomes a trace span.
Research support only, not legal or financial advice."""
import os
import threading
import time
from collections import defaultdict

from . import llm as L
from .corpus import load
from .embed import load_cache
from .pipelines import build

BUCKETS = (0.5, 1, 2, 5, 10, 30)

class Metrics:
    def __init__(self):
        self.lock = threading.Lock()
        self.count = defaultdict(int); self.hist = defaultdict(lambda: [0] * (len(BUCKETS) + 1)); self.sum = defaultdict(float)
        self.tokens = defaultdict(int); self.cost = defaultdict(float)

    def observe(self, pipeline: str, seconds: float, usage: dict, cost: float, ok: bool):
        with self.lock:
            self.count[(pipeline, "ok" if ok else "error")] += 1
            h = self.hist[pipeline]
            for i, b in enumerate(BUCKETS):
                if seconds <= b:
                    h[i] += 1
            h[-1] += 1
            self.sum[pipeline] += seconds
            for k in ("input_tokens", "output_tokens", "cache_creation_input_tokens", "cache_read_input_tokens"):
                self.tokens[(pipeline, k)] += int(usage.get(k, 0))
            self.cost[pipeline] += cost

    def render(self) -> str:
        out = ["# TYPE finlab_requests_total counter"]
        out += [f'finlab_requests_total{{pipeline="{p}",status="{s}"}} {n}' for (p, s), n in sorted(self.count.items())]
        out += ["# TYPE finlab_request_seconds histogram"]
        for p, h in sorted(self.hist.items()):
            out += [f'finlab_request_seconds_bucket{{pipeline="{p}",le="{b}"}} {h[i]}' for i, b in enumerate(BUCKETS)]
            out += [f'finlab_request_seconds_bucket{{pipeline="{p}",le="+Inf"}} {h[-1]}', f'finlab_request_seconds_sum{{pipeline="{p}"}} {self.sum[p]:.4f}',
                    f'finlab_request_seconds_count{{pipeline="{p}"}} {h[-1]}']
        out += ["# TYPE finlab_tokens_total counter"]
        out += [f'finlab_tokens_total{{pipeline="{p}",kind="{k}"}} {n}' for (p, k), n in sorted(self.tokens.items())]
        out += ["# TYPE finlab_cost_usd_total counter"] + [f'finlab_cost_usd_total{{pipeline="{p}"}} {c:.6f}' for p, c in sorted(self.cost.items())]
        return "\n".join(out) + "\n"

class Core:
    """Builds pipelines lazily and answers questions; shared by the HTTP service and the MCP tool."""
    def __init__(self):
        self.chunks = load()
        self.cache = load_cache()
        backend = os.environ.get("FINLAB_BACKEND", "stub")
        model = os.environ.get("FINLAB_MODEL", "haiku" if backend == "cli" else L.DEFAULT_MODEL)
        self.llm = {"stub": lambda: L.Stub(), "cli": lambda: L.ClaudeCLI(model), "api": lambda: L.Anthropic(model)}[backend]()
        self.embedder = self._embedder() if self.cache else None
        self.pipes, self.metrics = {}, Metrics()
        self.default = os.environ.get("FINLAB_PIPELINE", "hybrid")

    def _embedder(self):
        try:
            from fastembed import TextEmbedding
        except ImportError:
            return None
        from .embed import MODEL, QUERY_PREFIX
        try:
            m = TextEmbedding(MODEL, threads=1, max_length=256)
        except Exception:   # model not available: dense queries outside the cache will answer 422 instead of crashing the service
            return None
        return lambda q: [float(x) for x in next(iter(m.embed([QUERY_PREFIX + q])))]

    def pipeline(self, name: str):
        if name not in self.pipes:
            kw = {} if name in ("rag", "cag") else {"cache": self.cache, "embedder": self.embedder}
            self.pipes[name] = build(name, [c for c in self.chunks if c.kind != "news"] if name == "cag" else self.chunks, self.llm, **kw)
        return self.pipes[name]

    def ask(self, question: str, pipeline: str | None = None) -> dict:
        name = pipeline or self.default
        t, ok, usage, cost = time.perf_counter(), False, {}, 0.0
        try:
            span = _span(name)
            with span:
                a = self.pipeline(name).answer(question)
            usage, cost, ok = a.reply.usage, L.cost_usd(a.reply.usage), True
            return {"pipeline": name, "answer": a.text, "cited": a.cited, "abstained": a.abstained, "retrieved": a.retrieved[:10],
                    "seconds": round(time.perf_counter() - t, 3), "cost_usd": round(cost, 6)}
        finally:
            self.metrics.observe(name, time.perf_counter() - t, usage, cost, ok)

def _span(name: str):
    try:
        from opentelemetry import trace
        return trace.get_tracer("finlab").start_as_current_span("finlab.ask", attributes={"finlab.pipeline": name})
    except ImportError:
        import contextlib
        return contextlib.nullcontext()

def _setup_tracing():
    endpoint = os.environ.get("OTEL_EXPORTER_OTLP_ENDPOINT")
    if not endpoint:
        return
    try:
        from opentelemetry import trace
        from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
        from opentelemetry.sdk.resources import Resource
        from opentelemetry.sdk.trace import TracerProvider
        from opentelemetry.sdk.trace.export import BatchSpanProcessor
    except ImportError:
        return
    provider = TracerProvider(resource=Resource.create({"service.name": "finlab"}))
    provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter()))
    trace.set_tracer_provider(provider)

def create_app():
    from fastapi import FastAPI, HTTPException
    from fastapi.responses import PlainTextResponse
    from pydantic import BaseModel
    _setup_tracing()
    core, app = Core(), FastAPI(title="finlab")

    class Ask(BaseModel):
        question: str
        pipeline: str | None = None

    @app.get("/health")
    def health():
        return {"status": "ok", "chunks": len(core.chunks), "dense": bool(core.cache), "backend": type(core.llm).__name__}

    @app.get("/metrics", response_class=PlainTextResponse)
    def metrics():
        return core.metrics.render()

    @app.post("/ask")
    def ask(r: Ask):
        if r.pipeline and r.pipeline not in ("rag", "dense", "hybrid", "cag", "cagrag"):
            raise HTTPException(400, "unknown pipeline")
        if not r.question.strip() or len(r.question) > 1000:
            raise HTTPException(400, "question must be 1 to 1000 characters")
        try:
            return core.ask(r.question.strip(), r.pipeline)
        except KeyError as e:
            raise HTTPException(422, str(e))
    return app

def create_mcp():
    """MCP server (stdio) exposing one tool, `ask_sources`: python -m finlab.service mcp"""
    from mcp.server.fastmcp import FastMCP
    core, mcp = Core(), FastMCP("finlab")

    @mcp.tool()
    def ask_sources(question: str, pipeline: str = "hybrid") -> dict:
        """Answer a question about EU financial regulation (DORA, PSD2) and recent market news using only the stored sources, with citations."""
        return core.ask(question, pipeline)
    return mcp

if __name__ == "__main__":
    import sys
    if sys.argv[1:] == ["mcp"]:
        create_mcp().run()
    else:
        import uvicorn
        uvicorn.run(create_app(), host="0.0.0.0", port=int(os.environ.get("PORT", "8000")))
