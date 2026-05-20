from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from anthropic import Anthropic

from ..conflict.detector import ConflictReport
from ..logging_config import get_logger
from ..retrieval.fusion import RetrievedChunk

log = get_logger(__name__)


@dataclass
class Answer:
    text: str
    citations: list[dict[str, Any]] = field(default_factory=list)
    conflicts_surfaced: list[str] = field(default_factory=list)


SYSTEM_PROMPT = """\
You are a technical-support assistant. Answer using ONLY the provided context.

Rules:
- Cite sources inline as [docs:n] / [forum:n] / [blogs:n] using the indices below.
- Prefer official documentation over forum posts when they disagree.
- If the context has contradictions, mention them explicitly and explain which you trust.
- If the context is insufficient, say so — don't guess.
"""


class Answerer:
    def __init__(self, client: Anthropic, model: str, max_tokens: int = 800, temperature: float = 0.2):
        self.client = client
        self.model = model
        self.max_tokens = max_tokens
        self.temperature = temperature

    def answer(
        self,
        query: str,
        retrieved: list[RetrievedChunk],
        conflicts: ConflictReport | None = None,
    ) -> Answer:
        ctx_lines: list[str] = []
        citations: list[dict[str, Any]] = []
        for i, r in enumerate(retrieved, start=1):
            tag = f"[{r.chunk.source}:{i}]"
            ctx_lines.append(f"{tag} {r.chunk.text}")
            citations.append(
                {
                    "tag": tag,
                    "source": r.chunk.source,
                    "doc_id": r.chunk.doc_id,
                    "chunk_id": r.chunk.chunk_id,
                    "score": r.score,
                    "metadata": r.chunk.metadata,
                }
            )

        conflict_block = ""
        surfaced: list[str] = []
        if conflicts and conflicts.conflicts:
            lines = []
            for a, b, note in conflicts.conflicts:
                line = f"- '{a.text}' ({a.source}) vs '{b.text}' ({b.source}) — {note}"
                lines.append(line)
                surfaced.append(line)
            conflict_block = "\nKnown contradictions in context:\n" + "\n".join(lines) + "\n"

        user_msg = (
            f"Question: {query}\n\n"
            f"Context:\n" + "\n\n".join(ctx_lines) + "\n"
            f"{conflict_block}\n"
            f"Answer the question. Cite tags inline."
        )

        resp = self.client.messages.create(
            model=self.model,
            max_tokens=self.max_tokens,
            temperature=self.temperature,
            system=SYSTEM_PROMPT,
            messages=[{"role": "user", "content": user_msg}],
        )
        text = resp.content[0].text.strip()
        log.info(
            "answer_generated",
            query=query,
            num_citations=len(citations),
            num_conflicts=len(surfaced),
            sources_used=sorted({c["source"] for c in citations}),
        )
        return Answer(text=text, citations=citations, conflicts_surfaced=surfaced)
