from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path

import yaml

from multi_source_rag.pipeline import Pipeline


CONDITIONS = {
    "full": dict(use_rerank=True, use_conflict=True),
    "no_rerank": dict(use_rerank=False, use_conflict=True),
    "no_conflict": dict(use_rerank=True, use_conflict=False),
    "retrieval_only": dict(use_rerank=False, use_conflict=False),
}


def run(pipeline: Pipeline, queries: list[dict], condition: str, out_path: Path) -> None:
    flags = CONDITIONS[condition]
    rows: list[dict] = []
    for item in queries:
        answer, timings = pipeline.ask(
            item["question"], return_timings=True, **flags
        )
        sources_used = sorted({c["source"] for c in answer.citations})
        per_source = Counter(c["source"] for c in answer.citations)
        expected = set(item.get("expected_sources", []))
        hit = bool(expected & set(sources_used)) if expected else None

        row = {
            "condition": condition,
            "id": item["id"],
            "question": item["question"],
            "answer": answer.text,
            "sources_used": sources_used,
            "per_source_citations": dict(per_source),
            "expected_sources": sorted(expected),
            "source_overlap_hit": hit,
            "num_conflicts": len(answer.conflicts_surfaced),
            "conflicts": answer.conflicts_surfaced,
            "timings": {k: round(v, 3) for k, v in timings.items()},
        }
        rows.append(row)
        print(
            f"[{condition}] {item['id']}: sources={sources_used} "
            f"hit={hit} conflicts={len(answer.conflicts_surfaced)} "
            f"latency={sum(timings.values()):.2f}s"
        )

    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", encoding="utf-8") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    print(f"Wrote {out_path}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--condition",
        choices=list(CONDITIONS) + ["all"],
        default="full",
        help="Which ablation to run. 'all' runs every condition sequentially.",
    )
    parser.add_argument(
        "--queries",
        type=Path,
        default=Path(__file__).parent / "queries.yaml",
    )
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=Path(__file__).parent / "results",
    )
    args = parser.parse_args()

    spec = yaml.safe_load(args.queries.read_text(encoding="utf-8"))
    queries = spec["queries"]

    pipeline = Pipeline.build()

    conditions = list(CONDITIONS) if args.condition == "all" else [args.condition]
    for cond in conditions:
        run(pipeline, queries, cond, args.out_dir / f"{cond}.jsonl")


if __name__ == "__main__":
    main()
