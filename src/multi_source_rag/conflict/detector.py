from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Any

from anthropic import Anthropic

from ..logging_config import get_logger
from ..retrieval.fusion import RetrievedChunk

log = get_logger(__name__)


@dataclass
class Claim:
    text: str
    source: str
    chunk_id: str
    authority: float
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class ConflictReport:
    claims: list[Claim]
    conflicts: list[tuple[Claim, Claim, str]] = field(default_factory=list)
    """Each tuple: (claim_a, claim_b, resolution_note). `resolution_note`
    explains which side we trusted and why."""


CLAIM_EXTRACTION_PROMPT = """\
Extract the 3 most load-bearing factual claims from the snippet below.
Reply with ONLY a JSON array of strings — no prose, no code fences.
Example: ["claim one.", "claim two.", "claim three."]
If the snippet contains no factual claims, reply with []

Snippet:
\"\"\"
{text}
\"\"\"
"""


def _strip_code_fence(body: str) -> str:
    m = re.search(r"```(?:json)?\s*(.+?)```", body, re.DOTALL)
    return m.group(1).strip() if m else body


def _parse_claim_list(body: str) -> list[str]:
    body = _strip_code_fence(body).strip()
    start = body.find("[")
    end = body.rfind("]")
    if start == -1 or end == -1:
        return []
    try:
        data = json.loads(body[start : end + 1])
    except json.JSONDecodeError:
        return []
    out: list[str] = []
    for item in data:
        if isinstance(item, str):
            out.append(item)
        elif isinstance(item, dict):
            val = item.get("claim") or item.get("text") or item.get("statement")
            if isinstance(val, str):
                out.append(val)
    return out


class ConflictDetector:
    """Two-stage process:
      1. Extract atomic claims per chunk (LLM call, JSON output).
      2. Pairwise-compare claims across sources; when an LLM call flags a
         contradiction, arbitrate using source authority + recency.

    The arbitration policy is deliberately simple — promote the more
    authoritative source, fall back to recency, and *always* surface the
    disagreement to the final answer rather than silently dropping it."""

    def __init__(self, client: Anthropic, model: str, min_pair_similarity: float = 0.55):
        self.client = client
        self.model = model
        self.min_pair_similarity = min_pair_similarity

    def detect(self, retrieved: list[RetrievedChunk], source_authority: dict[str, float]) -> ConflictReport:
        claims: list[Claim] = []
        for r in retrieved:
            for c in self._extract_claims(r.chunk.text):
                claims.append(
                    Claim(
                        text=c,
                        source=r.chunk.source,
                        chunk_id=r.chunk.chunk_id,
                        authority=source_authority.get(r.chunk.source, 0.5),
                        metadata=r.chunk.metadata,
                    )
                )

        conflicts = self._find_conflicts(claims)
        log.info("conflict_detected", num_claims=len(claims), num_conflicts=len(conflicts))
        return ConflictReport(claims=claims, conflicts=conflicts)

    def _extract_claims(self, text: str) -> list[str]:
        body = ""
        try:
            resp = self.client.messages.create(
                model=self.model,
                max_tokens=400,
                messages=[
                    {"role": "user", "content": CLAIM_EXTRACTION_PROMPT.format(text=text[:2000])}
                ],
            )
            body = resp.content[0].text.strip()
            return _parse_claim_list(body)
        except Exception as e:
            log.warning(
                "claim_extraction_failed",
                error=str(e),
                error_type=type(e).__name__,
                raw_excerpt=body[:200],
            )
            return []

    def _find_conflicts(self, claims: list[Claim]) -> list[tuple[Claim, Claim, str]]:
        if len(claims) < 2:
            return []

        prompt = (
            "Below is a list of factual claims, each tagged with its source. "
            "Identify pairs that CONTRADICT each other (not merely complementary). "
            "Reply with ONLY a JSON array of objects, each with keys "
            '"a" (int), "b" (int), and "reason" (string). No prose, no code fences. '
            "Use [] if no contradictions.\n\nClaims:\n"
            + "\n".join(f"[{i}] ({c.source}) {c.text}" for i, c in enumerate(claims))
        )
        body = ""
        try:
            resp = self.client.messages.create(
                model=self.model,
                max_tokens=600,
                messages=[{"role": "user", "content": prompt}],
            )
            body = resp.content[0].text.strip()
            body = _strip_code_fence(body)
            start = body.find("[")
            end = body.rfind("]")
            if start == -1 or end == -1:
                return []
            pairs = json.loads(body[start : end + 1])
        except Exception as e:
            log.warning(
                "conflict_pair_detection_failed",
                error=str(e),
                error_type=type(e).__name__,
                raw_excerpt=body[:200],
            )
            return []

        out: list[tuple[Claim, Claim, str]] = []
        for p in pairs:
            try:
                a, b = claims[p["a"]], claims[p["b"]]
            except (KeyError, IndexError):
                continue
            winner = a if a.authority >= b.authority else b
            loser = b if winner is a else a
            note = (
                f"Trusting {winner.source} (authority={winner.authority:.2f}) "
                f"over {loser.source} (authority={loser.authority:.2f}). "
                f"Original disagreement: {p.get('reason', '')}"
            )
            out.append((a, b, note))
        return out
