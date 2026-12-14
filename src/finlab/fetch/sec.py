"""Optional stable corpus: the risk-factor and MD&A sections of a company's latest 10-K from SEC EDGAR.
EDGAR requires a descriptive User-Agent that identifies you. Set SEC_USER_AGENT="Your Name your-contact" in your environment; nothing is hardcoded here.
Status: written against the public EDGAR API description, not yet run. Filing HTML varies a lot, so the item split is best effort.
Usage: python -m finlab.fetch.sec TICKER_CIK=0000320193 [AAPL=0000320193]"""
import json
import os
import re
import sys
import urllib.request

from ..corpus import Chunk, load, save, split_long

def _get(url: str) -> bytes:
    ua = os.environ.get("SEC_USER_AGENT")
    if not ua:
        raise SystemExit('Set SEC_USER_AGENT="Your Name your-contact" (EDGAR asks every automated client to identify itself).')
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": ua}), timeout=60) as r:
        return r.read()

def latest_10k(cik: str) -> tuple[str, str]:
    d = json.loads(_get(f"https://data.sec.gov/submissions/CIK{int(cik):010d}.json"))
    f = d["filings"]["recent"]
    for form, acc, doc in zip(f["form"], f["accessionNumber"], f["primaryDocument"]):
        if form == "10-K":
            return acc, doc
    raise SystemExit(f"No 10-K found for CIK {cik}")

def items(text: str) -> dict[str, str]:
    parts = re.split(r"(?im)^\s*item\s+(1a|7)\.?\s", text)
    return {parts[i].upper(): parts[i + 1] for i in range(1, len(parts) - 1, 2)}

def main(argv):
    pairs = [a.split("=", 1) for a in argv if "=" in a]
    try:
        have = list(load())
    except FileNotFoundError:
        have = []
    for name, cik in pairs:
        acc, doc = latest_10k(cik)
        html = _get(f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{acc.replace('-', '')}/{doc}").decode("utf-8", "replace")
        text = re.sub(r"[ \t\r\f\v]+", " ", re.sub(r"(?s)<[^>]+>", "\n", re.sub(r"(?s)<(script|style)[^>]*>.*?</\1>", " ", html)))
        for item, body in items(text).items():
            have += split_long(Chunk(f"{name}:10K-Item{item}", name, f"{name} 10-K Item {item}", re.sub(r"\n\s*\n+", "\n", body).strip()[:60000], "filing"))
    print("written:", save(have))

if __name__ == "__main__":
    main(sys.argv[1:])
