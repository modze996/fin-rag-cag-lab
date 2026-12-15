"""Load test for the service: python eval/loadtest.py http://localhost:8000 [--pipeline hybrid] [--requests 200] [--concurrency 1,4,8]
Uses only the standard library. Questions come from eval/questions.jsonl with a numeric suffix so that every request is a new query
(forces live embedding instead of a cache hit). With FINLAB_BACKEND=stub this measures the service itself (retrieval, embedding, HTTP),
not the language model: real model latency is 3 to 8 seconds per answer and dominates everything else."""
import json
import statistics
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

def post(base: str, q: str, pipeline: str) -> tuple[float, int]:
    t = time.perf_counter()
    req = urllib.request.Request(base + "/ask", json.dumps({"question": q, "pipeline": pipeline}).encode(), {"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            r.read(); return time.perf_counter() - t, r.status
    except urllib.error.HTTPError as e:
        return time.perf_counter() - t, e.code

def main(argv):
    base = argv[0].rstrip("/")
    arg = lambda k, d: argv[argv.index(k) + 1] if k in argv else d
    pipeline, n = arg("--pipeline", "hybrid"), int(arg("--requests", "200"))
    qs = [json.loads(l)["q"] for l in (Path(__file__).parent / "questions.jsonl").read_text().splitlines() if l.strip()]
    print(f"| concurrency | requests | errors | req/s | p50 ms | p95 ms | max ms |  ({pipeline})\n|---|---|---|---|---|---|---|")
    k = 0
    for c in [int(x) for x in arg("--concurrency", "1,4,8").split(",")]:
        batch = [f"{qs[(k + i) % len(qs)]} (variant {k + i})" for i in range(n)]; k += n
        t = time.perf_counter()
        with ThreadPoolExecutor(c) as ex:
            res = list(ex.map(lambda q: post(base, q, pipeline), batch))
        wall = time.perf_counter() - t
        lat = sorted(r[0] * 1000 for r in res)
        print(f"| {c} | {n} | {sum(r[1] != 200 for r in res)} | {n / wall:.1f} | {statistics.median(lat):.0f} | {lat[int(.95 * (n - 1))]:.0f} | {lat[-1]:.0f} |")

if __name__ == "__main__":
    main(sys.argv[1:])
