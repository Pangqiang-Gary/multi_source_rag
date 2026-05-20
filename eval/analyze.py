from __future__ import annotations

import argparse
import json
import statistics
from collections import Counter, defaultdict
from pathlib import Path


def load_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def summarize(rows: list[dict]) -> dict:
    n = len(rows)
    if n == 0:
        return {"n": 0}

    hits = [r["source_overlap_hit"] for r in rows if r.get("source_overlap_hit") is not None]
    hit_rate = sum(hits) / len(hits) if hits else None

    src_counter: Counter[str] = Counter()
    for r in rows:
        for s, count in r.get("per_source_citations", {}).items():
            src_counter[s] += count

    timings = defaultdict(list)
    for r in rows:
        for k, v in r.get("timings", {}).items():
            timings[k].append(v)

    timing_stats = {
        k: {
            "mean": round(statistics.mean(v), 3),
            "p50": round(statistics.median(v), 3),
            "p95": round(sorted(v)[max(0, int(0.95 * len(v)) - 1)], 3) if v else 0,
            "max": round(max(v), 3) if v else 0,
        }
        for k, v in timings.items()
    }

    conflict_rate = sum(1 for r in rows if r.get("num_conflicts", 0) > 0) / n
    avg_conflicts = sum(r.get("num_conflicts", 0) for r in rows) / n

    return {
        "n": n,
        "source_overlap_hit_rate": round(hit_rate, 3) if hit_rate is not None else None,
        "total_citations_by_source": dict(src_counter),
        "conflict_query_rate": round(conflict_rate, 3),
        "avg_conflicts_per_query": round(avg_conflicts, 2),
        "timings_s": timing_stats,
    }


def print_table(summaries: dict[str, dict]) -> None:
    cols = list(summaries)
    print("\n=== Source overlap hit rate (higher = retrieves the right source) ===")
    for c in cols:
        s = summaries[c]
        print(f"  {c:<16} {s.get('source_overlap_hit_rate')}")

    print("\n=== Citations by source (total across all queries) ===")
    print(f"  {'condition':<16} {'docs':>6} {'forum':>6} {'blogs':>6}")
    for c in cols:
        s = summaries[c]["total_citations_by_source"]
        print(f"  {c:<16} {s.get('docs', 0):>6} {s.get('forum', 0):>6} {s.get('blogs', 0):>6}")

    print("\n=== Conflict surfacing rate ===")
    for c in cols:
        s = summaries[c]
        print(
            f"  {c:<16} queries_with_conflict={s.get('conflict_query_rate')}  "
            f"avg_conflicts/query={s.get('avg_conflicts_per_query')}"
        )

    print("\n=== Latency (seconds, mean / p95) ===")
    stages = ["retrieval_s", "rerank_s", "conflict_s", "generation_s"]
    print(f"  {'condition':<16} " + " ".join(f"{s:>20}" for s in stages))
    for c in cols:
        t = summaries[c].get("timings_s", {})
        cells = [f"{t.get(s, {}).get('mean', 0):.2f}/{t.get(s, {}).get('p95', 0):.2f}" for s in stages]
        print(f"  {c:<16} " + " ".join(f"{x:>20}" for x in cells))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--results-dir",
        type=Path,
        default=Path(__file__).parent / "results",
    )
    args = parser.parse_args()

    summaries: dict[str, dict] = {}
    for path in sorted(args.results_dir.glob("*.jsonl")):
        rows = load_jsonl(path)
        summaries[path.stem] = summarize(rows)

    if not summaries:
        print(f"No results found in {args.results_dir}. Run `python eval/run_eval.py --condition all` first.")
        return

    print_table(summaries)

    out = args.results_dir / "summary.json"
    out.write_text(json.dumps(summaries, indent=2), encoding="utf-8")
    print(f"\nWrote {out}")


if __name__ == "__main__":
    main()
