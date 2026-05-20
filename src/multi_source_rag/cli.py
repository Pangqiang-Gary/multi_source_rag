from __future__ import annotations

import argparse
import json
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")

from .pipeline import Pipeline


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="multi_source_rag")
    sub = parser.add_subparsers(dest="cmd", required=True)

    sub.add_parser("index", help="Load all sources and build BM25 + Chroma indexes.")

    ask_p = sub.add_parser("ask", help="Ask a question.")
    ask_p.add_argument("query", help="Question text.")
    ask_p.add_argument("--json", action="store_true", help="Emit JSON, not prose.")

    args = parser.parse_args(argv)
    pipeline = Pipeline.build()

    if args.cmd == "index":
        counts = pipeline.index()
        print(json.dumps({"indexed": counts}, indent=2))
        return 0

    if args.cmd == "ask":
        answer = pipeline.ask(args.query)
        if args.json:
            print(
                json.dumps(
                    {
                        "answer": answer.text,
                        "citations": answer.citations,
                        "conflicts": answer.conflicts_surfaced,
                    },
                    indent=2,
                    default=str,
                )
            )
        else:
            print(answer.text)
            print("\n--- citations ---")
            for c in answer.citations:
                print(f"{c['tag']}  source={c['source']}  doc={c['doc_id']}  score={c['score']:.3f}")
            if answer.conflicts_surfaced:
                print("\n--- conflicts ---")
                for line in answer.conflicts_surfaced:
                    print(line)
        return 0

    return 2


if __name__ == "__main__":
    sys.exit(main())
