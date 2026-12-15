"""Evaluation harness. For every question and pipeline it records:
 gold_hit        a gold article is among the cited ids (answer-level, article granularity)
 retrieval_hit   a gold article is among the chunks put into the prompt (rag/hybrid; for cag it is always true by construction)
 bad_citations   cited ids that do not exist in the corpus (invented sources)
 abstain_ok      for questions marked expect_abstain: the model said NOT FOUND IN SOURCES; for the rest: it did not
 judge           optional LLM-as-judge verdict on whether the cited sources support the answer (supported / partial / unsupported)
 latency, tokens, cost (estimate, prices in llm.py)
Run: python -m finlab.evaluate --pipelines rag,hybrid,cag [--limit N] [--judge] [--stub]"""
import argparse
import json
import statistics
import time
from pathlib import Path

from . import llm as L
from .corpus import base_id, load
from .pipelines import build

ROOT = Path(__file__).resolve().parents[2]

JUDGE_SYSTEM = ("You check whether an answer is supported by the cited sources. Reply with one word: supported, partial or unsupported. "
                "supported = every claim in the answer is backed by the sources; partial = some claims are not backed or are imprecise; "
                "unsupported = the answer contradicts or is not backed by the sources. Be strict.")

def load_questions(path: Path | None = None, status: set[str] | None = None) -> list[dict]:
    path = path or ROOT / "eval" / "questions.jsonl"
    qs = [json.loads(l) for l in path.read_text().splitlines() if l.strip()]
    return [q for q in qs if status is None or q.get("status") in status]

def validate_questions(qs: list[dict], corpus_ids: set[str]) -> list[str]:
    """Gold ids must exist as articles in the corpus. Returns problems (empty = fine)."""
    have = {base_id(i) for i in corpus_ids}
    return [f"{q['id']}: gold {g} not in corpus" for q in qs for g in q.get("gold", []) if g not in have]

def score_one(q: dict, ans, corpus_ids: set[str]) -> dict:
    gold = set(q.get("gold", []))
    cited = {base_id(i) for i in ans.cited}
    have = {base_id(i) for i in corpus_ids}
    retrieved = {base_id(i) for i in ans.retrieved}
    expect_abstain = bool(q.get("expect_abstain"))
    return {
        "gold_hit": bool(gold & cited) if gold else None,
        "retrieval_hit": bool(gold & retrieved) if gold else None,
        "gold_all": bool(gold <= cited) if gold else None,            # every needed article cited (matters for multi-article questions)
        "retrieval_all": bool(gold <= retrieved) if gold else None,
        "bad_citations": sorted(c for c in cited if c not in have),
        "abstain_ok": ans.abstained == expect_abstain,
    }

def judge(judge_llm, q: str, ans, by_id: dict) -> str:
    srcs = "\n\n".join(by_id[i].render() for i in ans.cited if i in by_id) or "(no valid citations)"
    r = judge_llm.ask(JUDGE_SYSTEM, f"QUESTION: {q}\n\nANSWER: {ans.text}\n\nCITED SOURCES:\n{srcs}", max_tokens=5)
    w = r.text.strip().lower().split()
    return w[0].strip(".*_`") if w else "unsupported"

def run(pipelines: list[str], qs: list[dict], chunks, model, judge_model=None, k: int = 5, cache=None, repeats: int = 1) -> list[dict]:
    corpus_ids = {c.id for c in chunks}
    by_id = {c.id: c for c in chunks}
    rows = []
    for name in pipelines:
        kw = {} if name == "cag" else {"k": 3 if name == "cagrag" else k}
        if name in ("dense", "hybrid", "cagrag"):
            kw["cache"] = cache
        p = build(name, [c for c in chunks if c.kind != "news"] if name == "cag" else chunks, model, **kw)
        for rep, q in [(r, q) for r in range(repeats) for q in qs]:
            t = time.perf_counter()
            a = p.answer(q["q"])
            row = {"pipeline": name, "id": q["id"], "rep": rep, "kind": q.get("kind", "regulation"), "type": q.get("type", "single"), "wall_s": time.perf_counter() - t, "answer": a.text, "cited": a.cited,
                   "tokens": a.reply.usage, "cost_usd": L.cost_usd(a.reply.usage), **score_one(q, a, corpus_ids)}
            if judge_model and not q.get("expect_abstain"):  # an abstention has nothing to be supported by
                row["judge"] = judge(judge_model, q["q"], a, {**by_id, **{base_id(i): by_id[i] for i in by_id}})
            rows.append(row)
    return rows

def summarize_by_kind(rows: list[dict]) -> str:
    out = []
    for kind in dict.fromkeys((r["kind"], r["type"]) for r in rows):
        out.append(f"\n**{kind[0]} / {kind[1]} questions**\n")
        out.append(summarize([r for r in rows if (r["kind"], r["type"]) == kind]))
    return "\n".join(out)

def summarize(rows: list[dict]) -> str:
    out = ["| pipeline | n | gold hit | gold all | retrieval hit | retrieval all | bad citations | abstain ok | judge supported | p50 s | p95 s | avg cost $ |", "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for name in dict.fromkeys(r["pipeline"] for r in rows):
        rs = [r for r in rows if r["pipeline"] == name]
        def frac(key):
            v = [r[key] for r in rs if r.get(key) is not None]
            return f"{sum(v) / len(v):.2f}" if v else "-"
        sup = [r["judge"] == "supported" for r in rs if "judge" in r]
        lat = sorted(r["wall_s"] for r in rs)
        p95 = lat[min(len(lat) - 1, int(0.95 * len(lat)))]
        out.append(f"| {name} | {len(rs)} | {frac('gold_hit')} | {frac('gold_all')} | {frac('retrieval_hit')} | {frac('retrieval_all')} | {sum(len(r['bad_citations']) for r in rs)} | {frac('abstain_ok')} | "
                   f"{(f'{sum(sup) / len(sup):.2f}' if sup else '-')} | {statistics.median(lat):.2f} | {p95:.2f} | {statistics.mean(r['cost_usd'] for r in rs):.4f} |")
    return "\n".join(out)

def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--pipelines", default="rag,dense,hybrid,cag,cagrag")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--judge", action="store_true")
    ap.add_argument("--stub", action="store_true", help="offline run with a deterministic stub model (wiring check only)")
    ap.add_argument("--backend", default="cli", choices=["cli", "api"], help="cli: local `claude` login, api: Anthropic API with ANTHROPIC_API_KEY")
    ap.add_argument("--model", default="haiku")
    ap.add_argument("--judge-model", default="sonnet")
    ap.add_argument("--repeats", type=int, default=1)
    ap.add_argument("--status", default="draft,checked,verified")
    a = ap.parse_args(argv)
    chunks = load()
    qs = load_questions(status=set(a.status.split(",")))
    if a.limit:
        qs = qs[:a.limit]
    problems = validate_questions(qs, {c.id for c in chunks})
    if problems:
        raise SystemExit("Gold ids missing from the corpus (fix questions.jsonl or fetch more documents):\n" + "\n".join(problems))
    def make(name):
        return L.Stub() if a.stub else (L.ClaudeCLI(name) if a.backend == "cli" else L.Anthropic(name))
    model = make(a.model)
    judge_model = make(a.judge_model) if a.judge else None
    from .embed import load_cache
    cache = None if a.stub else load_cache()
    if not a.stub and cache is None and set(a.pipelines.split(",")) & {"dense", "hybrid", "cagrag"}:
        raise SystemExit("No embedding cache: run `make embeddings` first (the hashed fallback is not a dense model).")
    rows = run(a.pipelines.split(","), qs, chunks, model, judge_model, cache=cache, repeats=a.repeats)
    out = ROOT / "eval" / "runs"; out.mkdir(parents=True, exist_ok=True)
    f = out / f"run-{time.strftime('%Y%m%d-%H%M%S')}{'-stub' if a.stub else ''}.jsonl"
    f.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))
    print("**all questions**\n"); print(summarize(rows)); print(summarize_by_kind(rows)); print("\nrun file:", f)

if __name__ == "__main__":
    main()
