# Multi-Source RAG for Technical Support

RAG over three heterogeneous sources — product **documentation**, customer **forum** threads, and technical **blogs** — with hybrid retrieval, reciprocal-rank fusion, cross-encoder reranking, and explicit conflict handling.

## Layout

```
multi_source_rag/
├── data/
│   ├── docs/     # Markdown product documentation
│   ├── forum/    # JSON forum threads (question + answers)
│   └── blogs/    # Markdown blog posts
├── src/multi_source_rag/
│   ├── config.py            # Config loader (config.yaml + .env)
│   ├── logging_config.py    # Structured JSON logging
│   ├── ingestion/           # Per-source loaders + chunkers
│   ├── retrieval/           # Hybrid (BM25 + dense) + RRF fusion
│   ├── rerank/              # Cross-encoder reranker
│   ├── conflict/            # Claim extraction + arbitration
│   ├── generation/          # Final answer composition
│   ├── pipeline.py          # End-to-end orchestrator
│   └── cli.py               # `python -m multi_source_rag.cli ask "..."`
├── eval/                    # Eval queries + scoring script
├── examples/                # 10+ example queries
├── tests/
├── config.yaml
├── .env.example
└── requirements.txt
```

## Setup

```bash
python -m venv .venv
.venv\Scripts\activate            # Windows
pip install -r requirements.txt
pip install -e .
copy .env.example .env            # then fill ANTHROPIC_API_KEY
```

## Workflow

1. **Drop data** into `data/docs`, `data/forum`, `data/blogs` (see `data/README.md` for formats).
2. **Build indexes** — `python -m multi_source_rag.cli index`
3. **Ask** — `python -m multi_source_rag.cli ask "How do I rotate API keys?"`
4. **Evaluate** — `python eval/run_eval.py`

## Design summary

| Requirement | Where it lives |
|---|---|
| Three data sources | `data/{docs,forum,blogs}` + `ingestion/{docs,forum,blog}.py` |
| Per-source chunking | `ingestion/docs.py` (markdown headers), `ingestion/forum.py` (thread), `ingestion/blog.py` (semantic + overlap) |
| Hybrid retrieval + weighting | `retrieval/hybrid.py` (BM25 + dense per source), `retrieval/fusion.py` (RRF with source weights) |
| Reranking | `rerank/cross_encoder.py` (BAAI/bge-reranker-base) |
| Conflict handling | `conflict/detector.py` (LLM claim extraction + source-authority arbitration) |
| Logging | `logging_config.py` (structlog → JSONL) — every stage logs retrieved chunks, scores, conflicts, final citations |
