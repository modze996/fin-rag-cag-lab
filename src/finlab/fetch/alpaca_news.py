"""Optional volatile corpus: market news from the Alpaca Market Data API (read-only; this repository contains no trading code).
Keys are read from the environment: ALPACA_API_KEY_ID and ALPACA_API_SECRET_KEY. Never put them in a file in this repository.
Status: written against the public API description, not yet run against a live account.
Usage: python -m finlab.fetch.alpaca_news AAPL,MSFT [--days 14] [--limit 200]"""
import json
import os
import sys
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

from ..corpus import Chunk, load, save

def fetch(symbols: str, days: int = 14, limit: int = 200) -> list[Chunk]:
    key, secret = os.environ.get("ALPACA_API_KEY_ID"), os.environ.get("ALPACA_API_SECRET_KEY")
    if not key or not secret:
        raise SystemExit("Set ALPACA_API_KEY_ID and ALPACA_API_SECRET_KEY in your environment (not in a file in this repo).")
    start = (datetime.now(timezone.utc) - timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ")
    out, token = [], None
    while len(out) < limit:
        qs = {"symbols": symbols, "start": start, "limit": min(50, limit - len(out)), "sort": "desc", "include_content": "false"}
        if token:
            qs["page_token"] = token
        req = urllib.request.Request("https://data.alpaca.markets/v1beta1/news?" + urllib.parse.urlencode(qs),
                                     headers={"APCA-API-KEY-ID": key, "APCA-API-SECRET-KEY": secret, "User-Agent": "finlab/0.1"})
        with urllib.request.urlopen(req, timeout=30) as r:
            d = json.load(r)
        for n in d.get("news", []):
            text = (n.get("summary") or n.get("headline") or "").strip()
            out.append(Chunk(f"NEWS:{n['id']}", "NEWS", f"{n.get('headline', '')} ({n.get('created_at', '')[:10]}, {n.get('source', '')}, {','.join(n.get('symbols', []))})", text, "news"))
        token = d.get("next_page_token")
        if not token:
            break
    return out

def main(argv):
    symbols = argv[0] if argv else "AAPL"
    days = int(argv[argv.index("--days") + 1]) if "--days" in argv else 14
    limit = int(argv[argv.index("--limit") + 1]) if "--limit" in argv else 200
    news = fetch(symbols, days, limit)
    try:
        have = [c for c in load() if c.kind != "news"]
    except FileNotFoundError:
        have = []
    print(f"{len(news)} news items; written:", save(have + news))

if __name__ == "__main__":
    main(sys.argv[1:])
