"""Corpus format: one JSON object per line in data/corpus.jsonl.
{"id": "DORA:Art.19", "doc": "DORA", "title": "Article 19 - Reporting of major ICT-related incidents", "text": "...", "kind": "regulation|news|filing"}
`kind` drives the stable-vs-volatile split: regulation and filings are stable (candidates for CAG), news is volatile (candidates for RAG)."""
import json
from dataclasses import dataclass
from pathlib import Path

DATA = Path(__file__).resolve().parents[2] / "data"

@dataclass(frozen=True)
class Chunk:
    id: str
    doc: str
    title: str
    text: str
    kind: str = "regulation"

    def render(self) -> str:
        return f"[{self.id}] {self.title}\n{self.text}"

def load(path: Path | None = None, kinds: set[str] | None = None) -> list[Chunk]:
    path = path or DATA / "corpus.jsonl"
    out = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        o = json.loads(line)
        c = Chunk(o["id"], o["doc"], o.get("title", ""), o["text"], o.get("kind", "regulation"))
        if kinds is None or c.kind in kinds:
            out.append(c)
    return out

def save(chunks: list[Chunk], path: Path | None = None) -> Path:
    path = path or DATA / "corpus.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        for c in chunks:
            f.write(json.dumps(c.__dict__, ensure_ascii=False) + "\n")
    return path

def split_long(c: Chunk, max_chars: int = 3000) -> list[Chunk]:
    """Split a long article on paragraph boundaries; ids get a part suffix: DORA:Art.19#2."""
    if len(c.text) <= max_chars:
        return [c]
    parts, cur = [], ""
    for para in c.text.split("\n"):
        if cur and len(cur) + len(para) > max_chars:
            parts.append(cur); cur = ""
        cur += para + "\n"
    if cur.strip():
        parts.append(cur)
    return [Chunk(f"{c.id}#{i}", c.doc, c.title, p.strip(), c.kind) for i, p in enumerate(parts, 1)]

def base_id(chunk_id: str) -> str:
    """DORA:Art.19#2 -> DORA:Art.19 (citations are evaluated at article level)."""
    return chunk_id.split("#")[0]
