from __future__ import annotations

from dataclasses import dataclass

from anthropic import Anthropic

from .config import Config, load_config
from .conflict.detector import ConflictDetector
from .generation.answerer import Answer, Answerer
from .ingestion import BlogLoader, DocsLoader, ForumLoader
from .ingestion.base import Chunk
from .logging_config import configure_logging, get_logger
from .rerank.cross_encoder import CrossEncoderReranker
from .retrieval.hybrid import HybridRetriever


LOADERS = {
    "docs": DocsLoader,
    "forum": ForumLoader,
    "blogs": BlogLoader,
}


@dataclass
class Pipeline:
    config: Config
    retriever: HybridRetriever
    reranker: CrossEncoderReranker | None
    conflict_detector: ConflictDetector | None
    answerer: Answerer

    @classmethod
    def build(cls, config: Config | None = None) -> "Pipeline":
        cfg = config or load_config()
        configure_logging(cfg.log_dir, cfg.logging.get("level", "INFO"))

        retriever = HybridRetriever(
            sources={
                name: {"weight": s.weight, "authority": s.authority}
                for name, s in cfg.sources.items()
            },
            embedding_model=cfg.embedding_model,
            chroma_dir=cfg.chroma_dir,
        )

        client = Anthropic(api_key=cfg.anthropic_api_key) if cfg.anthropic_api_key else None
        if client is None:
            raise RuntimeError("ANTHROPIC_API_KEY not set — fill .env before running.")

        reranker = (
            CrossEncoderReranker(
                model_name=cfg.reranker_model,
                batch_size=int(cfg.rerank.get("batch_size", 16)),
            )
            if cfg.rerank.get("enabled", True)
            else None
        )
        conflict_detector = (
            ConflictDetector(
                client=client,
                model=cfg.anthropic_model,
                min_pair_similarity=float(cfg.conflict.get("min_pair_similarity", 0.55)),
            )
            if cfg.conflict.get("enabled", True)
            else None
        )
        answerer = Answerer(
            client=client,
            model=cfg.anthropic_model,
            max_tokens=int(cfg.generation.get("max_tokens", 800)),
            temperature=float(cfg.generation.get("temperature", 0.2)),
        )
        return cls(
            config=cfg,
            retriever=retriever,
            reranker=reranker,
            conflict_detector=conflict_detector,
            answerer=answerer,
        )

    def index(self) -> dict[str, int]:
        log = get_logger(__name__)
        chunks_by_source: dict[str, list[Chunk]] = {}
        for name, src_cfg in self.config.sources.items():
            loader_cls = LOADERS[name]
            loader = loader_cls(root=src_cfg.path, chunking=src_cfg.chunking)
            chunks = list(loader.load())
            chunks_by_source[name] = chunks
            log.info("loaded_source", source=name, num_chunks=len(chunks))
        self.retriever.index(chunks_by_source)
        return {k: len(v) for k, v in chunks_by_source.items()}

    def ask(
        self,
        query: str,
        *,
        use_rerank: bool = True,
        use_conflict: bool = True,
        return_timings: bool = False,
    ) -> Answer | tuple[Answer, dict[str, float]]:
        import time

        log = get_logger(__name__)
        log.info("query_received", query=query, use_rerank=use_rerank, use_conflict=use_conflict)
        timings: dict[str, float] = {}

        if not any(idx.chunks for idx in self.retriever.indexes.values()):
            self.retriever.attach_existing()

        t0 = time.perf_counter()
        retrieved = self.retriever.retrieve(
            query,
            per_source_top_k=int(self.config.retrieval["per_source_top_k"]),
            fused_top_k=int(self.config.retrieval["fused_top_k"]),
            rrf_k=int(self.config.retrieval["rrf_k"]),
        )
        timings["retrieval_s"] = time.perf_counter() - t0

        authority = {name: s.authority for name, s in self.config.sources.items()}
        if use_rerank and self.reranker:
            t0 = time.perf_counter()
            retrieved = self.reranker.rerank(
                query,
                retrieved,
                top_k=int(self.config.rerank["top_k"]),
                source_authority=authority,
            )
            timings["rerank_s"] = time.perf_counter() - t0
        else:
            retrieved = retrieved[: int(self.config.rerank["top_k"])]
            timings["rerank_s"] = 0.0

        conflicts = None
        if use_conflict and self.conflict_detector:
            t0 = time.perf_counter()
            conflicts = self.conflict_detector.detect(retrieved, authority)
            timings["conflict_s"] = time.perf_counter() - t0
        else:
            timings["conflict_s"] = 0.0

        t0 = time.perf_counter()
        answer = self.answerer.answer(query, retrieved, conflicts)
        timings["generation_s"] = time.perf_counter() - t0

        return (answer, timings) if return_timings else answer
