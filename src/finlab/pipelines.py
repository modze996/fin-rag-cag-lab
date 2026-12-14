"""Three ways to answer from a corpus:
 rag     retrieve top-k chunks (BM25), put only those in the prompt
 hybrid  retrieve top-k chunks (BM25 + dense, fused), put only those in the prompt
 cag     put the whole stable corpus into a cached system block, no retrieval
Every answer must cite chunk ids in square brackets, or say NOT FOUND IN SOURCES."""
import re
from dataclasses import dataclass, field

from .corpus import Chunk, base_id
from .llm import Reply
from .retrieval import BM25, Hybrid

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

class RAG:
    name = "rag"
    def __init__(self, chunks: list[Chunk], llm, k: int = 5):
        self.index, self.llm, self.k = BM25(chunks), llm, k

    def retrieve(self, q: str) -> list[Chunk]:
        return [c for c, _ in self.index.search(q, self.k)]

    def answer(self, q: str) -> Answer:
        ctx = self.retrieve(q)
        body = "\n\n".join(c.render() for c in ctx) or "(no sources found)"
        r = self.llm.ask(SYSTEM, f"SOURCES:\n{body}\n\nQUESTION: {q}")
        return Answer(r.text, cited_ids(r.text), [c.id for c in ctx], r)

class HybridRAG(RAG):
    name = "hybrid"
    def __init__(self, chunks: list[Chunk], llm, k: int = 5, dense_model: str | None = None):
        self.index, self.llm, self.k = Hybrid(chunks, dense_model), llm, k

    def retrieve(self, q: str) -> list[Chunk]:
        return self.index.search(q, self.k)

class CAG:
    name = "cag"
    def __init__(self, chunks: list[Chunk], llm):
        self.chunks, self.llm = chunks, llm
        self.context = "SOURCES:\n" + "\n\n".join(c.render() for c in chunks)

    def answer(self, q: str) -> Answer:
        r = self.llm.ask(SYSTEM, f"QUESTION: {q}", cached_context=self.context)
        return Answer(r.text, cited_ids(r.text), [c.id for c in self.chunks], r)

def build(name: str, chunks: list[Chunk], llm, **kw):
    return {"rag": RAG, "hybrid": HybridRAG, "cag": CAG}[name](chunks, llm, **kw)

__all__ = ["RAG", "HybridRAG", "CAG", "Answer", "cited_ids", "build", "base_id"]
