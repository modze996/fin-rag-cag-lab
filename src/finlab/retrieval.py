"""Retrievers without heavy dependencies. BM25 is pure Python; the dense retriever reads real model vectors from the cache built by finlab.embed and falls
back to hashed character n-gram vectors (tests only). Hybrid fuses both with reciprocal rank fusion."""
import math
import re
import zlib
from collections import Counter, defaultdict

from .corpus import Chunk

_TOK = re.compile(r"[A-Za-z0-9ÄÖÜäöüß]+")

def tokenize(text: str) -> list[str]:
    return [t.lower() for t in _TOK.findall(text)]

class BM25:
    def __init__(self, chunks: list[Chunk], k1: float = 1.5, b: float = 0.75):
        self.chunks, self.k1, self.b = chunks, k1, b
        self.tf = [Counter(tokenize(c.title + " " + c.text)) for c in chunks]
        self.len = [sum(t.values()) for t in self.tf]
        self.avg = (sum(self.len) / len(self.len)) if self.len else 0.0
        df = Counter(w for t in self.tf for w in t)
        n = len(chunks)
        self.idf = {w: math.log(1 + (n - d + 0.5) / (d + 0.5)) for w, d in df.items()}

    def search(self, query: str, k: int = 5) -> list[tuple[Chunk, float]]:
        q = tokenize(query)
        scores = []
        for i, tf in enumerate(self.tf):
            s = 0.0
            for w in q:
                f = tf.get(w, 0)
                if f:
                    s += self.idf.get(w, 0) * f * (self.k1 + 1) / (f + self.k1 * (1 - self.b + self.b * self.len[i] / (self.avg or 1)))
            if s > 0:
                scores.append((self.chunks[i], s))
        return sorted(scores, key=lambda x: -x[1])[:k]

class Dense:
    """Dense retrieval. With the embedding cache from finlab.embed (real model vectors) it needs no ML dependency; without it, it falls
    back to hashed character n-gram vectors (useful for tests, NOT a dense model, `backend` tells which one is active)."""
    def __init__(self, chunks: list[Chunk], cache: dict | None = None, embedder=None):
        self.chunks, self.cache, self.embedder = chunks, cache, embedder   # embedder(query) -> vector, for live queries (service)
        if cache:
            self.vecs = [cache["chunks"][c.id] for c in chunks]      # a missing id means the cache is stale: fail loudly
        else:
            self.vecs = [self._hash(c.title + " " + c.text) for c in chunks]

    @property
    def backend(self) -> str:
        return self.cache["model"] if self.cache else "hashed-ngrams"

    @staticmethod
    def _hash(text: str) -> dict[int, float]:
        v: dict[int, float] = defaultdict(float)
        t = " ".join(tokenize(text))[:4000]
        for n in (3, 4):
            for i in range(len(t) - n + 1):
                v[zlib.crc32(t[i:i + n].encode()) % 8192] += 1.0
        norm = math.sqrt(sum(x * x for x in v.values())) or 1.0
        return {k: x / norm for k, x in v.items()}

    def search(self, query: str, k: int = 5) -> list[tuple[Chunk, float]]:
        if self.cache:
            q = self.cache["queries"].get(query) or (self.embedder(query) if self.embedder else None)
            if q is None:
                raise KeyError(f"query not in the embedding cache: {query!r} (run `make embeddings`)")
            sc = [(c, sum(a * b for a, b in zip(q, v))) for c, v in zip(self.chunks, self.vecs)]
        else:
            qv = self._hash(query)
            sc = [(c, sum(x * v.get(i, 0.0) for i, x in qv.items())) for c, v in zip(self.chunks, self.vecs)]
        return sorted([s for s in sc if s[1] > 0], key=lambda x: -x[1])[:k]

def rrf(rankings: list[list[Chunk]], k: int = 5, c: int = 60) -> list[Chunk]:
    """Reciprocal rank fusion over several ranked lists."""
    score: dict[str, float] = defaultdict(float)
    by_id: dict[str, Chunk] = {}
    for r in rankings:
        for rank, ch in enumerate(r, 1):
            score[ch.id] += 1.0 / (c + rank)
            by_id[ch.id] = ch
    return [by_id[i] for i, _ in sorted(score.items(), key=lambda x: -x[1])[:k]]

class Hybrid:
    def __init__(self, chunks: list[Chunk], cache: dict | None = None, embedder=None):
        self.bm25, self.dense = BM25(chunks), Dense(chunks, cache, embedder)

    def search(self, query: str, k: int = 5) -> list[Chunk]:
        pool = max(k * 3, 10)
        return rrf([[c for c, _ in self.bm25.search(query, pool)], [c for c, _ in self.dense.search(query, pool)]], k)
