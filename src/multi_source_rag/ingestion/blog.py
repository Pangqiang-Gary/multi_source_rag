from __future__ import annotations

from pathlib import Path
from typing import Iterable

from langchain_text_splitters import RecursiveCharacterTextSplitter

from .base import BaseLoader, Chunk


class BlogLoader(BaseLoader):
    """Blogs are long-form narrative — split with recursive character
    splitting + overlap so cross-paragraph arguments stay coherent. (Swap to
    a semantic splitter once you have embeddings warmed up.)"""

    source_name = "blogs"

    def load(self) -> Iterable[Chunk]:
        max_chars = int(self.chunking.get("max_chars", 1000))
        overlap = int(self.chunking.get("overlap", 150))
        splitter = RecursiveCharacterTextSplitter(
            chunk_size=max_chars,
            chunk_overlap=overlap,
            separators=["\n\n", "\n", ". ", " "],
        )

        for path in sorted(self.root.rglob("*.md")):
            text = path.read_text(encoding="utf-8")
            title, body = _extract_title(text)
            doc_id = str(path.relative_to(self.root))
            for i, piece in enumerate(splitter.split_text(body)):
                yield Chunk(
                    text=piece,
                    source=self.source_name,
                    doc_id=doc_id,
                    metadata={
                        "path": str(path),
                        "title": title,
                        "chunk_index": i,
                    },
                )


def _extract_title(text: str) -> tuple[str, str]:
    lines = text.splitlines()
    for i, line in enumerate(lines):
        if line.startswith("# "):
            return line[2:].strip(), "\n".join(lines[i + 1 :])
    return "", text
