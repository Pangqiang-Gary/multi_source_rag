from __future__ import annotations

import logging
import sys
from pathlib import Path

import structlog


def configure_logging(log_dir: Path, level: str = "INFO") -> structlog.BoundLogger:
    log_dir.mkdir(parents=True, exist_ok=True)
    log_file = log_dir / "rag.jsonl"

    file_handler = logging.FileHandler(log_file, encoding="utf-8")
    file_handler.setLevel(level)

    stream_handler = logging.StreamHandler(sys.stderr)
    stream_handler.setLevel(level)

    logging.basicConfig(
        format="%(message)s",
        handlers=[file_handler, stream_handler],
        level=level,
    )

    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso"),
            structlog.processors.JSONRenderer(),
        ],
        wrapper_class=structlog.make_filtering_bound_logger(
            getattr(logging, level.upper(), logging.INFO)
        ),
        cache_logger_on_first_use=True,
    )
    return structlog.get_logger("multi_source_rag")


def get_logger(name: str = "multi_source_rag") -> structlog.BoundLogger:
    return structlog.get_logger(name)
