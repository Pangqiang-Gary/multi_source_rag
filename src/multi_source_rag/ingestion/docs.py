from __future__ import annotations

import re
from pathlib import Path
from typing import Iterable

from .base import BaseLoader, Chunk

_HEADER_RE = re.compile(r"^(#{1,6})\s+(.*)$")


class DocsLoader(BaseLoader):
    """Markdown docs: split along header hierarchy and keep the section path
    as metadata so retrieval can show the user *where* in the docs the answer
    came from."""

    source_name = "docs"

    def load(self) -> Iterable[Chunk]:
        max_chars = int(self.chunking.get("max_chars", 1200))
        for md_path in sorted(self.root.rglob("*.md")):
            text = md_path.read_text(encoding="utf-8")
            for chunk in self._split_markdown(md_path, text, max_chars):
                yield chunk

    def _split_markdown(self, path: Path, text: str, max_chars: int) -> Iterable[Chunk]:
        doc_id = str(path.relative_to(self.root))
        section_stack: list[str] = []
        buf: list[str] = []
        buf_len = 0

        def flush() -> Chunk | None:
            if not buf:
                return None
            body = "\n".join(buf).strip()
            if not body:
                return None
            return Chunk(
                text=body,
                source=self.source_name,
                doc_id=doc_id,
                metadata={
                    "path": str(path),
                    "section_path": " > ".join(section_stack),
                },
            )

        for line in text.splitlines():
            m = _HEADER_RE.match(line)
            if m:
                chunk = flush()
                if chunk:
                    yield chunk
                buf = []
                buf_len = 0
                depth = len(m.group(1))
                section_stack = section_stack[: depth - 1] + [m.group(2).strip()]
                buf.append(line)
                buf_len += len(line)
                continue
            buf.append(line)
            buf_len += len(line) + 1
            if buf_len >= max_chars:
                chunk = flush()
                if chunk:
                    yield chunk
                buf = []
                buf_len = 0

        chunk = flush()
        if chunk:
            yield chunk
