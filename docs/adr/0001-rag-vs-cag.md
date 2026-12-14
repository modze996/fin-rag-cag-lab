# ADR 0001: compare RAG, hybrid and CAG on a split corpus

Status: accepted (prototype)

## Context
Regulation (DORA, PSD2) is long, versioned and changes rarely. Market news is short and changes by the hour. One retrieval strategy for both is probably wrong.
Cache-augmented generation (CAG) puts the whole stable corpus into a cached prompt prefix and skips retrieval. Retrieval-augmented generation (RAG) puts only the top-k chunks into the prompt.

## Decision
- Keep three pipelines behind one interface: `rag` (BM25), `hybrid` (BM25 + dense, reciprocal rank fusion) and `cag` (stable corpus in a cached system block).
- Corpus entries carry a `kind`: `regulation` and `filing` are stable, `news` is volatile. CAG only ever sees stable kinds; news goes through retrieval.
- Evaluate all three on the same questions with the same metrics: gold article hit, invented citations, abstention on unanswerable questions, optional LLM-as-judge on support, latency and cost.
- Citations are chunk ids in square brackets and are checked mechanically against the corpus. A cited id that does not exist counts as an invented source.

## Consequences
- The comparison is only as good as the question set. Questions start as `draft`, gold articles are checked against the corpus automatically, a human marks a question `verified` after reading the article.
- Cost numbers use configurable prices (`llm.py`); they are estimates until the prices there match the provider's list.
- CAG is limited by the context window; the split by `kind` and, if needed, by document keeps it inside it.
- This is research support. It does not give legal or financial advice.
