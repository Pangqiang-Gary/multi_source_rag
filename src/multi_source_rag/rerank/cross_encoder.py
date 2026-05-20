from __future__ import annotations

from sentence_transformers import CrossEncoder

from ..logging_config import get_logger
from ..retrieval.fusion import RetrievedChunk

log = get_logger(__name__)


class CrossEncoderReranker:
    """Cross-encoder reranking applied *after* fusion so cross-source
    candidates compete head-to-head. We blend the cross-encoder score with
    the per-source authority weight — relevance alone isn't enough when a
    forum post and an official doc say different things."""

    def __init__(self, model_name: str, batch_size: int = 16, authority_weight: float = 0.15):
        self.model = CrossEncoder(model_name)
        self.batch_size = batch_size
        self.authority_weight = authority_weight

    def rerank(
        self,
        query: str,
        candidates: list[RetrievedChunk],
        top_k: int,
        source_authority: dict[str, float] | None = None,
    ) -> list[RetrievedChunk]:
        if not candidates:
            return []

        pairs = [(query, c.chunk.text) for c in candidates]
        scores = self.model.predict(pairs, batch_size=self.batch_size).tolist()

        authority = source_authority or {}
        reranked: list[tuple[float, RetrievedChunk]] = []
        for cand, score in zip(candidates, scores):
            auth = authority.get(cand.chunk.source, 0.5)
            blended = float(score) + self.authority_weight * auth
            cand.score = blended
            reranked.append((blended, cand))

        reranked.sort(key=lambda x: x[0], reverse=True)
        top = [c for _, c in reranked[:top_k]]

        log.info(
            "reranked",
            num_in=len(candidates),
            num_out=len(top),
            top_sources=[c.chunk.source for c in top],
        )
        return top
