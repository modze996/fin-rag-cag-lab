# fin-rag-cag-lab

When should a question about financial regulation or market news be answered with retrieval (RAG), with the whole corpus in a cached prompt (CAG), or with both?
This repository answers that on public data and measures it.

- **Stable corpus (CAG candidate):** EU regulation fetched from the Publications Office of the EU, currently DORA (2022/2554) and PSD2 (2015/2366), split by article. Optional: SEC 10-K sections.
- **Volatile corpus (RAG candidate):** market news from the Alpaca Market Data API (read-only, optional).
- **Pipelines:** `rag` (BM25), `hybrid` (BM25 + dense with reciprocal rank fusion), `cag` (stable corpus in a cached system block).
- **Evaluation:** gold article hit, retrieval hit, invented citations, abstention on unanswerable questions, optional LLM-as-judge on support, latency and cost per question.

> Research prototype. It is not legal or financial advice, and it does not trade. The repository contains no trading code.

## Quick start

```bash
make test        # 10 offline unit tests, no network, no API key
make fetch       # downloads DORA and PSD2 into data/corpus.jsonl (about 380k characters)
make eval-stub   # wiring check with a stub model: the numbers are NOT results
pip install -e ".[llm]" && export ANTHROPIC_API_KEY=...   # your own key, from your shell
make eval        # real run, writes eval/runs/*.jsonl and prints a table
```

Docker: `docker compose run --rm eval` (the key is taken from your shell environment).

## Data and keys

- EU legal acts come from `publications.europa.eu` via content negotiation on the CELEX number. The EUR-Lex website sits behind a bot challenge and is not used. Check the reuse conditions of the Publications Office before redistributing the texts; `data/` is git-ignored on purpose.
- SEC EDGAR asks automated clients to identify themselves: set `SEC_USER_AGENT="Your Name your-contact"` in your environment.
- Alpaca keys go into `ALPACA_API_KEY_ID` and `ALPACA_API_SECRET_KEY` in your environment. Never commit keys. Use read-only market data keys.
- The SEC and Alpaca fetchers are written against the public API descriptions and have not been run against live services yet.

## Evaluation protocol

`eval/questions.jsonl` holds the questions: `q`, `gold` (article ids such as `DORA:Art.19`), `status` (`draft` or `verified`) and `expect_abstain` for unanswerable ones.
Gold ids are validated against the corpus on every run. A question becomes `verified` after a human reads the article and confirms the gold set.
Every answer must cite chunk ids in square brackets or reply `NOT FOUND IN SOURCES`. Cited ids that do not exist in the corpus are counted as invented sources.

## Results

Not yet. The first real run needs an API key and a larger, verified question set. This section will hold the comparison table and the reading of it.
With the stub model the only meaningful number is the retrieval hit rate of BM25 on the draft questions, which shows that the gold articles are reachable at all.

## Roadmap

1. Grow the question set to 40 to 60 questions, verify gold articles, add numeric-exactness questions on 10-K sections.
2. First real comparison: rag vs hybrid vs cag, with the judge, three repeats.
3. News as the volatile corpus: questions whose answer changes with the date; measure freshness.
4. Service: FastAPI endpoint and an MCP tool `ask_sources`.
5. Operations: container image, Helm chart on k3s or kind, OpenTelemetry traces, cost and latency dashboards, load test, CI/CD.

## Layout

```
src/finlab/corpus.py        corpus format, chunk splitting
src/finlab/fetch/           eurlex.py, sec.py, alpaca_news.py
src/finlab/retrieval.py     BM25, dense (hashed n-grams fallback), reciprocal rank fusion
src/finlab/pipelines.py     rag, hybrid, cag, citation parsing
src/finlab/llm.py           Anthropic client with prompt caching, offline stub, cost estimate
src/finlab/evaluate.py      metrics, judge, summary table
eval/questions.jsonl        evaluation questions
docs/adr/                   decisions
tests/                      offline unit tests
```

## Measurement (3 repeats, 55 questions)

Answer model `haiku` and judge `sonnet`, both via the local `claude` CLI (real token usage and cost). 55 questions (14 about news, 7 that the sources cannot answer), 3 repeats = 165 answers per pipeline. All questions have status `checked` (an evidence pattern was found in the gold article by a script), none is `verified` by a person yet. The news questions are bound to the snapshot of 2026-12-14. Embeddings: `BAAI/bge-small-en-v1.5` (chunks cut at 256 tokens). The judge is one model and was not spot-checked, so treat the `judge supported` column as relative, not absolute.

Pipelines: `rag` = BM25, `dense` = embeddings only, `hybrid` = BM25 + dense with reciprocal rank fusion, `cag` = the whole stable corpus (DORA, PSD2, about 120k tokens) in a cached system block, `cagrag` = the same cached block plus hybrid retrieval over news.

| pipeline | gold cited | retrieval hit | abstain ok | judge supported | p50 s | avg cost $ |
|---|---|---|---|---|---|---|
| rag | 0.92 | 0.94 | 0.95 | 0.72 | 3.2 | 0.0011 |
| dense | 0.95 | 0.96 | 0.98 | 0.72 | 3.4 | 0.0009 |
| hybrid | 0.97 | 1.00 | 1.00 | 0.71 | 3.4 | 0.0033 |
| cag | 0.72 | 0.75 | 0.78 | 0.38 | 3.4 | 0.0098 |
| cagrag | 0.97 | 1.00 | 0.99 | 0.58 | 3.3 | 0.0091 |

Regulation questions only: gold cited rag 0.90, dense 0.94, hybrid 0.96, cag 0.95, cagrag 0.95; judge supported 0.62 / 0.62 / 0.61 / 0.47 / 0.48. News questions: rag, dense and hybrid reach 1.00 on both gold and judge; `cag` cannot see news by construction (0.00, it correctly answers NOT FOUND); `cagrag` 1.00 gold, 0.89 judge.

Reading, with the caveats above:
- For these question types, lexical and dense retrieval are close, and hybrid is best by a small margin (0.97 vs 0.92 for BM25 alone). Three repeats show a spread of 2 to 3 answers out of 55 per pipeline, so differences of a few points are noise; only the BM25 vs hybrid and the CAG gaps are larger than that.
- CAG cites the right article as often as the retrieval pipelines on regulation questions, but the judge rates its answers as fully supported less often (0.47 vs 0.61) and it costs about eight times more per question, even with the prompt cache. It cannot handle volatile sources at all.
- CAG + RAG is the only design that covers both stable and volatile sources, at the CAG price.
- Hybrid used about 3.5 times more input tokens than BM25 per question (retrieved articles are longer), which explains its higher cost. Not investigated further.
- Open: gold answers are not reviewed by a person; one judge model; small question set; no test for multi-article questions or for sources that contradict each other.

## Service

`make embeddings` builds the dense vectors in a container. `docker build -f Dockerfile.service -t finlab:0.1.0 .` builds the service image (it needs `data/corpus.jsonl` and `data/embeddings.json`, which are not in git; the embedding model is baked in). Endpoints: `GET /health`, `GET /metrics` (Prometheus), `POST /ask`. `python -m finlab.service mcp` starts an MCP server with the tool `ask_sources`. Without an API key the service runs with the stub backend (`FINLAB_BACKEND=stub`) which returns placeholder answers; use `api` with `ANTHROPIC_API_KEY`. Helm chart in `deploy/helm/finlab`, CI in `.github/workflows/ci.yml`. Tracing: set `OTEL_EXPORTER_OTLP_ENDPOINT`.

Not yet done: running the chart on k3s/kind, a load test, dashboards, tests of the MCP tool.
