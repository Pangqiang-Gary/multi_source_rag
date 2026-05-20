from __future__ import annotations

import hashlib
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable


@dataclass
class Chunk:
    """A retrievable unit. `source` ties it back to its origin collection."""

    text: str
    source: str
    doc_id: str
    chunk_id: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.chunk_id:
            h = hashlib.sha1(f"{self.doc_id}::{self.text}".encode()).hexdigest()[:16]
            self.chunk_id = f"{self.source}-{h}"


class BaseLoader(ABC):
    """Walks a source directory and yields chunks. Each subclass owns its own
    chunking strategy because the three sources differ in structure."""

    source_name: str = ""

    def __init__(self, root: Path, chunking: dict[str, Any]):
        self.root = Path(root)
        self.chunking = chunking

    @abstractmethod
    def load(self) -> Iterable[Chunk]:
        ...
