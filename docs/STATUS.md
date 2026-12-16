# Status (2026-12-15)

Goal: compare retrieval-augmented generation (RAG), cache-augmented generation (CAG) and combinations on public financial sources
(DORA, PSD2, market news), with a reproducible evaluation and a small service around the best candidate. Research support only,
not legal or financial advice; the repository contains no trading code.

## Done
- Corpus: DORA and PSD2 (EUR-Lex via the Publications Office endpoint), 234 chunks; market news from the Alpaca market data API (150 items, snapshot 2026-12-14).
- Pipelines: `rag` (BM25), `dense` (bge-small embeddings, cached vectors), `hybrid` (BM25 + dense, reciprocal rank fusion), `cag` (whole stable corpus in a cached prompt), `cagrag` (cached stable corpus + retrieved news). Retrieval pipelines share a context budget of 8000 characters.
- Evaluation: 85 questions (41 single-article, 21 paraphrases, 9 multi-article, 14 news; 7 unanswerable), three repeats, optional LLM judge, backend through the local `claude` command (real token usage and cost) or the API.
- Service: FastAPI (`/ask`, `/health`, `/metrics`), MCP tool `ask_sources`, container image, Helm chart, CI workflow, optional OpenTelemetry tracing.
- Tests: 14 unit tests (`make test`).
- Operations checks: `helm lint` and `helm template` pass (3 objects, optional ServiceMonitor); Prometheus scrapes `/metrics` (target up, counters visible); Grafana dashboard JSON written (`deploy/monitoring/dashboard.json`, syntax valid, not yet opened in Grafana); load test `eval/loadtest.py` (stub backend, so it measures the service, not the model).

## Results (run of 2026-12-15, answer model haiku, 3 repeats)
Share of answers that cite the right article (all needed articles for multi-article questions in brackets):

| question type | BM25 | dense | hybrid | CAG | CAG + RAG |
|---|---|---|---|---|---|
| single-article | 0.85 | 0.91 | 0.98 | 0.95 | 0.91 |
| paraphrase | 0.10 | 0.62 | 0.38 | 0.89 | 0.71 |
| multi-article | 0.78 (0.33) | 1.00 (0.52) | 1.00 (0.56) | 1.00 (0.85) | 1.00 (0.78) |
| news | 1.00 | 1.00 | 1.00 | 0.00 | 1.00 |

Reading: BM25 fails on rephrased questions; dense helps, hybrid is worse than dense there (the fusion dilutes good dense hits); CAG is best on paraphrases and
multi-article questions but cannot see volatile sources and puts about 121,000 tokens into every prompt (roughly 40 times a retrieval pipeline).
The LLM judge is not usable for this comparison yet: it rates correct CAG answers "partial" when they add details from articles they do not cite.

## Load test (1 CPU, 700 MB limit, stub model, live query embedding)
| pipeline | concurrency | req/s | p50 | p95 |
|---|---|---|---|---|
| rag | 1 / 8 | 161 / 237 | 5 ms / 32 ms | 9 ms / 50 ms |
| hybrid | 1 / 8 | 20.5 / 20.7 | 47 ms / 382 ms | 59 ms / 562 ms |

Hybrid saturates at about 21 requests per second on one CPU (embedding the query and scoring all chunks in pure Python); memory stayed near 310 MB. A real answer takes 3 to 8 seconds from the language model, so the service is not the bottleneck. No errors in 720 requests per pipeline.

## Open
- Second-model review of 20 sampled answers done (`docs/codex-review.md`); the judge column is kept only as a rough hint. A human look at the 4 disagreement cases is still open.
- Gold answers are `checked` by script, none is `verified` by a person.
- Two token outliers in the dense pipeline (96,680 and 290,971 tokens) are not explained; use medians for cost.
- 21 paraphrases and 9 multi-article questions are a small sample.
- Not yet done: chart on a real cluster (k3s or kind; the host has 4 GB of RAM and runs other services, so a cluster was not started), Grafana run, MCP tool test, README results update.
- Licence: MIT (added).
