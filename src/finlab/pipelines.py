"""Ways to answer from a corpus:
 rag     retrieve top-k chunks (BM25), put only those in the prompt
 dense   retrieve top-k chunks (embedding similarity), put only those in the prompt
 hybrid  retrieve top-k chunks (BM25 + dense, fused), put only those in the prompt
 cag     put the whole stable corpus into a cached system block, no retrieval (news is not stable and is left out)
 cagrag  stable corpus cached as in cag, news retrieved per question (hybrid) and added to the user turn
Every answer must cite chunk ids in square brackets, or say NOT FOUND IN SOURCES."""
import re
from dataclasses import dataclass, field

from .corpus import Chunk, base_id
from .llm import Reply
from .retrieval import BM25, Dense, Hybrid

SYSTEM = ("You answer questions about financial regulation and market news using ONLY the sources provided. "
          "Cite the sources you rely on by their id in square brackets, for example [DORA:Art.19]. "
          "If the sources do not contain the answer, reply exactly: NOT FOUND IN SOURCES. "
          "Quote numbers, deadlines and thresholds exactly as in the source. This is research support, not legal or financial advice.")

@dataclass
class Answer:
    text: str
    cited: list[str]                  # chunk ids cited in the answer
    retrieved: list[str]              # chunk ids put in the prompt (cag: all)
    reply: Reply = field(default_factory=lambda: Reply(""))

    @property
    def abstained(self) -> bool:
        return "NOT FOUND IN SOURCES" in self.text

def cited_ids(text: str) -> list[str]:
    ids = []
    for m in re.findall(r"\[([^\[\]]+)\]", text):
        for part in m.split(","):
            p = part.strip()
            if re.match(r"^[A-Za-z0-9_.-]+:[A-Za-z0-9_.#-]+$", p):
                ids.append(p)
    return list(dict.fromkeys(ids))

BUDGET = 8000   # characters of retrieved text per question (about 2000 tokens), the same for every retrieval pipeline

def fit(chunks: list[Chunk], budget: int = BUDGET) -> list[Chunk]:
    """Keep chunks in rank order while they fit the budget; the first one is cut if it alone is too long. Makes the cost of
    retrieval pipelines comparable (a method that retrieves longer articles no longer pays for it in tokens)."""
    out, used = [], 0
    for c in chunks:
        n = len(c.render())
        if out and used + n > budget:
            continue
        if not out and n > budget:
            c = Chunk(c.id, c.doc, c.title, c.text[:max(0, budget - len(c.title) - len(c.id) - 8)], c.kind)
            n = len(c.render())
        out.append(c); used += n
    return out

class RAG:
    name = "rag"
    def __init__(self, chunks: list[Chunk], llm, k: int = 5):
        self.index, self.llm, self.k = BM25(chunks), llm, k

    def retrieve(self, q: str) -> list[Chunk]:
        return [c for c, _ in self.index.search(q, self.k)]

    def answer(self, q: str) -> Answer:
        ctx = fit(self.retrieve(q))
        body = "\n\n".join(c.render() for c in ctx) or "(no sources found)"
        r = self.llm.ask(SYSTEM, f"SOURCES:\n{body}\n\nQUESTION: {q}")
        return Answer(r.text, cited_ids(r.text), [c.id for c in ctx], r)

class HybridRAG(RAG):
    name = "hybrid"
    def __init__(self, chunks: list[Chunk], llm, k: int = 5, cache: dict | None = None, embedder=None):
        self.index, self.llm, self.k = Hybrid(chunks, cache, embedder), llm, k

    def retrieve(self, q: str) -> list[Chunk]:
        return self.index.search(q, self.k)

class DenseRAG(RAG):
    name = "dense"
    def __init__(self, chunks: list[Chunk], llm, k: int = 5, cache: dict | None = None, embedder=None):
        self.index, self.llm, self.k = Dense(chunks, cache, embedder), llm, k

    def retrieve(self, q: str) -> list[Chunk]:
        return [c for c, _ in self.index.search(q, self.k)]

class CAG:
    name = "cag"
    def __init__(self, chunks: list[Chunk], llm):
        self.chunks, self.llm = chunks, llm
        self.context = "SOURCES:\n" + "\n\n".join(c.render() for c in chunks)

    def answer(self, q: str) -> Answer:
        r = self.llm.ask(SYSTEM, f"QUESTION: {q}", cached_context=self.context)
        return Answer(r.text, cited_ids(r.text), [c.id for c in self.chunks], r)

class CAGRAG:
    """Stable sources (regulation, filings) sit in the cached block, volatile sources (news) are retrieved per question (hybrid)."""
    name = "cagrag"
    def __init__(self, chunks: list[Chunk], llm, k: int = 3, cache: dict | None = None, embedder=None):
        stable = [c for c in chunks if c.kind != "news"]
        self.llm, self.k = llm, k
        self.context = "SOURCES (stable):\n" + "\n\n".join(c.render() for c in stable)
        self.stable_ids = [c.id for c in stable]
        news = [c for c in chunks if c.kind == "news"]
        self.index = Hybrid(news, cache, embedder) if news else None

    def answer(self, q: str) -> Answer:
        fresh = fit(self.index.search(q, self.k)) if self.index else []
        body = "\n\n".join(c.render() for c in fresh) or "(no recent sources found)"
        r = self.llm.ask(SYSTEM, f"RECENT SOURCES (retrieved):\n{body}\n\nQUESTION: {q}", cached_context=self.context)
        return Answer(r.text, cited_ids(r.text), self.stable_ids + [c.id for c in fresh], r)

def build(name: str, chunks: list[Chunk], llm, **kw):
    return {"rag": RAG, "dense": DenseRAG, "hybrid": HybridRAG, "cag": CAG, "cagrag": CAGRAG}[name](chunks, llm, **kw)

__all__ = ["RAG", "HybridRAG", "CAG", "Answer", "cited_ids", "build", "base_id"]
