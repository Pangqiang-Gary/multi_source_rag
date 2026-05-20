from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable

import chromadb
from chromadb.config import Settings
from rank_bm25 import BM25Okapi
from sentence_transformers import SentenceTransformer

from ..ingestion.base import Chunk
from ..logging_config import get_logger
from .fusion import RetrievedChunk, reciprocal_rank_fusion

log = get_logger(__name__)


def _tokenize(text: str) -> list[str]:
    return [t.lower() for t in text.split() if t]


@dataclass
class SourceIndex:
    """One source = one BM25 index + one Chroma collection. Keeping them
    separate (instead of one global index) is what lets us reason about
    per-source contributions in the logs."""

    name: str
    weight: float
    authority: float
    chunks: list[Chunk] = field(default_factory=list)
    bm25: BM25Okapi | None = None
    collection: chromadb.Collection | None = None

    def add(self, chunks: list[Chunk]) -> None:
        self.chunks.extend(chunks)

    def build_bm25(self) -> None:
        tokenized = [_tokenize(c.text) for c in self.chunks]
        self.bm25 = BM25Okapi(tokenized) if tokenized else None

    def search_bm25(self, query: str, top_k: int) -> list[Chunk]:
        if not self.bm25:
            return []
        scores = self.bm25.get_scores(_tokenize(query))
        order = sorted(range(len(scores)), key=lambda i: scores[i], reverse=True)[:top_k]
        return [self.chunks[i] for i in order if scores[i] > 0]

    def search_dense(self, query_embedding: list[float], top_k: int) -> list[Chunk]:
        if self.collection is None:
            return []
        res = self.collection.query(query_embeddings=[query_embedding], n_results=top_k)
        ids = res.get("ids", [[]])[0]
        by_id = {c.chunk_id: c for c in self.chunks}
        return [by_id[i] for i in ids if i in by_id]


class HybridRetriever:
    def __init__(
        self,
        sources: dict[str, dict],
        embedding_model: str,
        chroma_dir: Path,
    ):
        self.chroma_dir = Path(chroma_dir)
        self.chroma_dir.mkdir(parents=True, exist_ok=True)
        self._client = chromadb.PersistentClient(
            path=str(self.chroma_dir), settings=Settings(anonymized_telemetry=False)
        )
        self._embedder = SentenceTransformer(embedding_model)
        self.indexes: dict[str, SourceIndex] = {
            name: SourceIndex(
                name=name, weight=cfg["weight"], authority=cfg["authority"]
            )
            for name, cfg in sources.items()
        }

    def index(self, chunks_by_source: dict[str, list[Chunk]]) -> None:
        for name, chunks in chunks_by_source.items():
            idx = self.indexes[name]
            idx.add(chunks)
            idx.build_bm25()

            collection = self._client.get_or_create_collection(name=name)
            if chunks:
                embeddings = self._embedder.encode(
                    [c.text for c in chunks],
                    show_progress_bar=False,
                    convert_to_numpy=True,
                ).tolist()
                collection.upsert(
                    ids=[c.chunk_id for c in chunks],
                    embeddings=embeddings,
                    metadatas=[{"source": c.source, "doc_id": c.doc_id} for c in chunks],
                    documents=[c.text for c in chunks],
                )
            idx.collection = collection
            log.info(
                "indexed_source",
                source=name,
                num_chunks=len(chunks),
                weight=idx.weight,
                authority=idx.authority,
            )

    def attach_existing(self) -> None:
        """Load chunks back from Chroma when the BM25 index isn't in memory
        (e.g. CLI `ask` after a prior `index` run)."""
        for name, idx in self.indexes.items():
            collection = self._client.get_or_create_collection(name=name)
            data = collection.get()
            ids = data.get("ids", [])
            docs = data.get("documents", [])
            metas = data.get("metadatas", [])
            chunks = [
                Chunk(
                    text=docs[i],
                    source=metas[i].get("source", name),
                    doc_id=metas[i].get("doc_id", ""),
                    chunk_id=ids[i],
                    metadata=metas[i],
                )
                for i in range(len(ids))
            ]
            idx.chunks = chunks
            idx.build_bm25()
            idx.collection = collection

    def retrieve(self, query: str, per_source_top_k: int, fused_top_k: int, rrf_k: int) -> list[RetrievedChunk]:
        q_emb = self._embedder.encode([query], convert_to_numpy=True)[0].tolist()
        ranked_lists: dict[str, list[Chunk]] = {}
        source_weights: dict[str, float] = {}

        for name, idx in self.indexes.items():
            bm25_hits = idx.search_bm25(query, per_source_top_k)
            dense_hits = idx.search_dense(q_emb, per_source_top_k)
            ranked_lists[f"{name}:bm25"] = bm25_hits
            ranked_lists[f"{name}:dense"] = dense_hits
            source_weights[f"{name}:bm25"] = idx.weight
            source_weights[f"{name}:dense"] = idx.weight

            log.info(
                "per_source_retrieval",
                source=name,
                bm25_hits=len(bm25_hits),
                dense_hits=len(dense_hits),
            )

        fused = reciprocal_rank_fusion(
            ranked_lists, source_weights=source_weights, k=rrf_k, top_n=fused_top_k
        )
        log.info("fused_retrieval", num_results=len(fused))
        return fused
