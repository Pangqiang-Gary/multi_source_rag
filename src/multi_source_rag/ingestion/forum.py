from __future__ import annotations

import json
from pathlib import Path
from typing import Iterable

from .base import BaseLoader, Chunk


class ForumLoader(BaseLoader):
    """Forum threads chunk by *thread*, not by line. The question + accepted
    answer (or top-voted answer) form one unit so the LLM sees Q & A together.
    Unaccepted answers become their own chunks with lower-confidence metadata
    so the conflict layer can downweight them."""

    source_name = "forum"

    def load(self) -> Iterable[Chunk]:
        max_chars = int(self.chunking.get("max_chars", 1500))
        accepted_only = bool(self.chunking.get("include_accepted_only", False))

        for thread_path in sorted(self.root.rglob("*.json")):
            data = json.loads(thread_path.read_text(encoding="utf-8"))
            yield from self._split_thread(thread_path, data, max_chars, accepted_only)

    def _split_thread(
        self, path: Path, data: dict, max_chars: int, accepted_only: bool
    ) -> Iterable[Chunk]:
        doc_id = str(path.relative_to(self.root))
        title = data.get("title", "")
        question = data.get("question", "") or data.get("body", "")
        answers = data.get("answers", [])

        accepted = [a for a in answers if a.get("accepted")]
        primary_answer = accepted[0] if accepted else (
            max(answers, key=lambda a: a.get("votes", 0)) if answers else None
        )

        if primary_answer:
            text = self._truncate(
                f"Q: {title}\n{question}\n\nA: {primary_answer.get('body', '')}",
                max_chars,
            )
            yield Chunk(
                text=text,
                source=self.source_name,
                doc_id=doc_id,
                metadata={
                    "path": str(path),
                    "title": title,
                    "accepted": bool(primary_answer.get("accepted")),
                    "votes": int(primary_answer.get("votes", 0)),
                    "author": primary_answer.get("author", ""),
                    "created_at": primary_answer.get("created_at", ""),
                },
            )

        if accepted_only:
            return

        for ans in answers:
            if ans is primary_answer:
                continue
            text = self._truncate(
                f"Q: {title}\n{question}\n\nA: {ans.get('body', '')}", max_chars
            )
            yield Chunk(
                text=text,
                source=self.source_name,
                doc_id=doc_id,
                metadata={
                    "path": str(path),
                    "title": title,
                    "accepted": False,
                    "votes": int(ans.get("votes", 0)),
                    "author": ans.get("author", ""),
                    "created_at": ans.get("created_at", ""),
                },
            )

    @staticmethod
    def _truncate(text: str, max_chars: int) -> str:
        return text if len(text) <= max_chars else text[:max_chars] + "..."
