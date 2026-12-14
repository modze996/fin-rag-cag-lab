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

## First measurement (one run, not yet a conclusion)

Model `haiku` via the local `claude` CLI, judge `sonnet`, 41 questions (5 unanswerable), all with status `checked` (evidence found in the corpus by a script, not yet reviewed by a person). One repeat only, so differences of a few points are noise.

| pipeline | gold cited | retrieval hit | bad citations | abstain ok | judge: supported / partial / unsupported (36 answerable) | avg cost $ |
|---|---|---|---|---|---|---|
| rag (BM25) | 0.89 | 0.92 | 0 | 0.93 | 22 / 10 / 4 | 0.0016 |
| hybrid | 0.86 | 0.89 | 0 | 0.90 | 22 / 10 / 4 | 0.0016 |
| cag (whole corpus, ~120k tokens cached) | 0.94 | 1.00 | 0 | 0.98 | 16 / 14 / 6 | 0.0087 |

Reading: CAG finds and cites the right article most often but produces more answers the judge rates only partial or unsupported, at about five times the cost per question even with the prompt cache (the first call writes the cache for about 0.12 $). Hybrid brings nothing over BM25 here, and the dense part is only the hashed n-gram fallback, so this says little about real embeddings. Next: three repeats, review of the gold answers, and checking whether the judge is too strict.
