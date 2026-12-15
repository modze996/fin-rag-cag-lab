"""Real dense embeddings without adding a heavy dependency to the evaluation host.
`python -m finlab.embed build` runs where `fastembed` is installed (see the Makefile target `embeddings`, which uses a container)
and writes data/embeddings.json with one vector per chunk and one per evaluation question. `Dense` then only needs this file:
chunk vectors are looked up by id, query vectors by the exact query text, and a query that is not in the cache raises an error
(a silent fallback to another method would corrupt the comparison)."""
import json
import sys
from pathlib import Path

from .corpus import DATA, load

MODEL = "BAAI/bge-small-en-v1.5"
PATH = DATA / "embeddings.json"
QUERY_PREFIX = "Represent this sentence for searching relevant passages: "   # recommended for bge retrieval queries

def build() -> None:
    from fastembed import TextEmbedding
    chunks = load()
    qs = [json.loads(l)["q"] for l in (DATA.parent / "eval" / "questions.jsonl").read_text().splitlines() if l.strip()]
    m = TextEmbedding(MODEL, threads=1, max_length=256)
    cv = list(m.embed([(c.title + ". " + c.text)[:1000] for c in chunks], batch_size=2))
    qv = list(m.embed([QUERY_PREFIX + q for q in qs]))
    PATH.write_text(json.dumps({"model": MODEL, "chunks": {c.id: [round(float(x), 5) for x in v] for c, v in zip(chunks, cv)},
                                "queries": {q: [round(float(x), 5) for x in v] for q, v in zip(qs, qv)}}))
    print(f"{len(cv)} chunk vectors, {len(qv)} query vectors, model {MODEL} -> {PATH}")

def load_cache() -> dict | None:
    return json.loads(PATH.read_text()) if PATH.exists() else None

if __name__ == "__main__":
    if sys.argv[1:] == ["build"]:
        build()
