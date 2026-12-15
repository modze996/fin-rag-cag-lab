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

## Open
- Human review of 20 sampled answers (`eval/runs/review.md`, not committed) to decide whether the judge column is kept.
- Gold answers are `checked` by script, none is `verified` by a person.
- Two token outliers in the dense pipeline (96,680 and 290,971 tokens) are not explained; use medians for cost.
- 21 paraphrases and 9 multi-article questions are a small sample.
- Not yet done: chart on a local cluster (k3s or kind), load test, dashboards, MCP tool test, README results update.
- Licence for publication still to be chosen.
