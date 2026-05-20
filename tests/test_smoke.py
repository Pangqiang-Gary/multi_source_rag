from pathlib import Path

from multi_source_rag.config import load_config
from multi_source_rag.ingestion.base import Chunk
from multi_source_rag.retrieval.fusion import reciprocal_rank_fusion


def test_config_loads():
    cfg = load_config()
    assert set(cfg.sources) == {"docs", "forum", "blogs"}
    assert cfg.sources["docs"].weight == 1.0


def test_rrf_orders_by_weighted_rank():
    a = Chunk(text="alpha", source="docs", doc_id="1")
    b = Chunk(text="bravo", source="forum", doc_id="2")
    c = Chunk(text="charlie", source="blogs", doc_id="3")

    ranked = {
        "docs:dense": [a, b],
        "forum:dense": [b, c],
        "blogs:dense": [c, a],
    }
    fused = reciprocal_rank_fusion(
        ranked, source_weights={"docs:dense": 1.0, "forum:dense": 0.5, "blogs:dense": 0.7}, k=60
    )
    assert fused, "fusion should return results"
    assert fused[0].chunk.source in {"docs", "blogs"}


def test_chunk_id_is_stable():
    c1 = Chunk(text="hello", source="docs", doc_id="a.md")
    c2 = Chunk(text="hello", source="docs", doc_id="a.md")
    assert c1.chunk_id == c2.chunk_id
