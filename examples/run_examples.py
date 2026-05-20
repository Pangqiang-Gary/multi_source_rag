from __future__ import annotations

from multi_source_rag.pipeline import Pipeline

EXAMPLES = [
    "How do I rotate API keys without downtime?",
    "What is the rate limit for the /messages endpoint?",
    "Why am I getting 429 errors after upgrading to v3?",
    "What changed between v2 and v3 of the SDK?",
    "How do other users handle webhook retries?",
    "Is there a recommended pattern for batching requests?",
    "How do I configure SSO with Okta?",
    "Has anyone successfully integrated with Snowflake?",
    "What is the difference between a workspace and an organization?",
    "Why does my dashboard show stale data after a deploy?",
]


def main() -> None:
    pipeline = Pipeline.build()
    for q in EXAMPLES:
        print("=" * 80)
        print("Q:", q)
        ans = pipeline.ask(q)
        print("A:", ans.text)
        print("Sources:", sorted({c["source"] for c in ans.citations}))
        if ans.conflicts_surfaced:
            print("Conflicts:")
            for line in ans.conflicts_surfaced:
                print("  ", line)


if __name__ == "__main__":
    main()
