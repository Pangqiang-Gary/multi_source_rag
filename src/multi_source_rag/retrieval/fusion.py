from __future__ import annotations

from dataclasses import dataclass, field
from typing import Iterable

from ..ingestion.base import Chunk


@dataclass
class RetrievedChunk:
    chunk: Chunk
    score: float
    per_retriever_ranks: dict[str, int] = field(default_factory=dict)


def reciprocal_rank_fusion(
    ranked_lists: dict[str, list[Chunk]],
    *,
    source_weights: dict[str, float] | None = None,
    k: int = 60,
    top_n: int | None = None,
) -> list[RetrievedChunk]:
    """RRF across heterogeneous retrievers.

    Why RRF and not weighted score sum: BM25 and dense scores live on
    different scales (and Chroma's "distance" is not comparable to a BM25
    score). Rank-based fusion is scale-free, which is exactly what we want
    when mixing sparse + dense + multiple sources.

    `source_weights` multiplies the RRF contribution per retriever key —
    use it to bias toward authoritative sources (docs > blogs > forum).
    """
    weights = source_weights or {}
    fused: dict[str, RetrievedChunk] = {}

    for retriever_key, ranked in ranked_lists.items():
        w = weights.get(retriever_key, 1.0)
        for rank, chunk in enumerate(ranked):
            contribution = w / (k + rank + 1)
            existing = fused.get(chunk.chunk_id)
            if existing is None:
                fused[chunk.chunk_id] = RetrievedChunk(
                    chunk=chunk,
                    score=contribution,
                    per_retriever_ranks={retriever_key: rank + 1},
                )
            else:
                existing.score += contribution
                existing.per_retriever_ranks[retriever_key] = rank + 1

    ordered = sorted(fused.values(), key=lambda r: r.score, reverse=True)
    return ordered[:top_n] if top_n else ordered
