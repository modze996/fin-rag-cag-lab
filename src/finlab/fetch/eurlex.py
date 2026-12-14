"""Fetch EU legal acts from the Publications Office of the EU (official open endpoint, content negotiation on the CELEX number).
The EUR-Lex website itself sits behind a bot challenge; this endpoint is the documented programmatic route. No challenge is bypassed.
Usage: python -m finlab.fetch.eurlex DORA=32022R2554 PSD2=32015L2366 [--lang eng]"""
import re
import sys
import urllib.request
from html.parser import HTMLParser

from ..corpus import Chunk, load, save, split_long, DATA

UA = "finlab/0.1 (research prototype)"

def download(celex: str, lang: str = "eng") -> str:
    req = urllib.request.Request(
        f"https://publications.europa.eu/resource/celex/{celex}",
        headers={"User-Agent": UA, "Accept": "application/xhtml+xml", "Accept-Language": lang})
    with urllib.request.urlopen(req, timeout=120) as r:
        return r.read().decode("utf-8", "replace")

class _Articles(HTMLParser):
    """Collects <div id="art_N" class="eli-subdivision"> blocks as plain text lines (one per <p>/<tr>/<li>)."""
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.arts: dict[str, list[str]] = {}
        self._stack: list[str | None] = []   # per open div: article number or None
        self._cur: str | None = None
        self._line: list[str] = []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "div":
            m = re.fullmatch(r"art_(\d+[a-z]?)", a.get("id", ""))
            if m and "eli-subdivision" in a.get("class", ""):
                self._cur = m.group(1); self.arts.setdefault(self._cur, [])
                self._stack.append(self._cur)
            else:
                self._stack.append(None)

    def handle_endtag(self, tag):
        if tag in ("p", "tr", "li", "div", "table"):
            self._flush()
        if tag == "div" and self._stack:
            if self._stack.pop() == self._cur and self._cur is not None:
                self._cur = None

    def handle_data(self, data):
        if self._cur is not None:
            self._line.append(data)

    def _flush(self):
        if self._cur is not None and self._line:
            t = re.sub(r"\s+", " ", "".join(self._line)).strip()
            if t:
                self.arts[self._cur].append(t)
        self._line = []

def parse_articles(xhtml: str, doc: str) -> list[Chunk]:
    p = _Articles(); p.feed(xhtml)
    chunks = []
    for num, lines in p.arts.items():
        if not lines:
            continue
        head = lines[0]                                   # "Article 19"
        title = f"{head} - {lines[1]}" if len(lines) > 1 and len(lines[1]) < 160 else head
        body = "\n".join(lines[2:] if len(lines) > 1 and len(lines[1]) < 160 else lines[1:])
        chunks.append(Chunk(f"{doc}:Art.{num}", doc, title, body, "regulation"))
    return chunks

def main(argv):
    lang = "eng"
    if "--lang" in argv:
        i = argv.index("--lang"); lang = argv[i + 1]; argv = argv[:i] + argv[i + 2:]
    pairs = [a.split("=", 1) for a in argv if "=" in a] or [("DORA", "32022R2554")]
    try:
        have = [c for c in load() if c.doc not in {d for d, _ in pairs}]
    except FileNotFoundError:
        have = []
    for doc, celex in pairs:
        chunks = [p for c in parse_articles(download(celex, lang), doc) for p in split_long(c)]
        print(f"{doc} ({celex}): {len(chunks)} chunks")
        have += chunks
    print("written:", save(have))

if __name__ == "__main__":
    main(sys.argv[1:])
