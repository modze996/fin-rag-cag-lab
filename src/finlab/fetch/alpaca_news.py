"""Optional volatile corpus: market news from the Alpaca Market Data API (read-only; this repository contains no trading code).
Credentials: the environment variables ALPACA_API_KEY_ID and ALPACA_API_SECRET_KEY, or the two-line file ~/.config/alpaca/key3.txt
(line 1 key id, line 2 secret). The code reads the file; it never prints it. Never put credentials in a file inside this repository.
Status: works with Trading API paper keys (key id starts with PK) on data.alpaca.markets. The Broker API sandbox keys do not
get news ("Subscription does not permit querying news"). Alpaca's edge blocks the default Python User-Agent (error 1010);
requests here send an honest "finlab/0.1".
Usage: python -m finlab.fetch.alpaca_news AAPL,MSFT [--days 14] [--limit 200]"""
import json
import os
import sys
from pathlib import Path
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

from ..corpus import Chunk, load, save

KEYFILE = Path.home() / ".config" / "alpaca" / "key3.txt"

def credentials() -> tuple[str, str]:
    key, secret = os.environ.get("ALPACA_API_KEY_ID"), os.environ.get("ALPACA_API_SECRET_KEY")
    if (not key or not secret) and KEYFILE.exists():
        lines = [x.strip() for x in KEYFILE.read_text().splitlines() if x.strip()]
        if len(lines) >= 2:
            key, secret = lines[0], lines[1]
    if not key or not secret:
        raise SystemExit("No Alpaca credentials: set ALPACA_API_KEY_ID / ALPACA_API_SECRET_KEY or create ~/.config/alpaca/key3.txt (two lines).")
    return key, secret

def fetch(symbols: str, days: int = 14, limit: int = 200) -> list[Chunk]:
    key, secret = credentials()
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
