from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml
from dotenv import load_dotenv

load_dotenv()

ROOT = Path(__file__).resolve().parents[2]


@dataclass
class SourceConfig:
    name: str
    path: Path
    weight: float
    authority: float
    chunking: dict[str, Any] = field(default_factory=dict)


@dataclass
class Config:
    sources: dict[str, SourceConfig]
    retrieval: dict[str, Any]
    rerank: dict[str, Any]
    conflict: dict[str, Any]
    generation: dict[str, Any]
    logging: dict[str, Any]

    anthropic_api_key: str = ""
    anthropic_model: str = "claude-sonnet-4-6"
    embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2"
    reranker_model: str = "BAAI/bge-reranker-base"
    chroma_dir: Path = ROOT / ".chroma"
    log_dir: Path = ROOT / "logs"


def load_config(path: str | Path = ROOT / "config.yaml") -> Config:
    raw = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    sources = {
        name: SourceConfig(
            name=name,
            path=(ROOT / cfg["path"]).resolve(),
            weight=float(cfg["weight"]),
            authority=float(cfg["authority"]),
            chunking=cfg.get("chunking", {}),
        )
        for name, cfg in raw["sources"].items()
    }
    return Config(
        sources=sources,
        retrieval=raw["retrieval"],
        rerank=raw["rerank"],
        conflict=raw["conflict"],
        generation=raw["generation"],
        logging=raw["logging"],
        anthropic_api_key=os.environ.get("ANTHROPIC_API_KEY", ""),
        anthropic_model=os.environ.get("ANTHROPIC_MODEL", "claude-sonnet-4-6"),
        embedding_model=os.environ.get(
            "EMBEDDING_MODEL", "sentence-transformers/all-MiniLM-L6-v2"
        ),
        reranker_model=os.environ.get("RERANKER_MODEL", "BAAI/bge-reranker-base"),
        chroma_dir=Path(os.environ.get("CHROMA_DIR", str(ROOT / ".chroma"))),
        log_dir=Path(os.environ.get("LOG_DIR", str(ROOT / "logs"))),
    )
