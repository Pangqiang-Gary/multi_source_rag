# Multi-Source RAG for Technical Support — Project Report

## 1. Overview

This project implements a retrieval-augmented question-answering system for a fictional SaaS product, **Acme Cloud**, drawing on three structurally and epistemically different knowledge sources:

| Source | Format | Authority | Typical content |
|---|---|---|---|
| **Documentation** | Markdown with `#`/`##`/`###` hierarchy | High (official) | API reference, configuration, troubleshooting |
| **Forum** | JSON threads (question + answers with votes/acceptance) | Low (peer-authored, includes outdated/wrong answers) | Community Q&A |
| **Blogs** | Long-form Markdown | Medium (mixed Acme engineering + community) | Tutorials, postmortems, design discussions |

The system answers customer questions by:

1. Loading each source with a chunker tailored to its structure.
2. Indexing each source separately (BM25 + dense embeddings, kept in distinct collections).
3. Hybrid retrieval per source, then reciprocal-rank fusion with per-source weights.
4. Cross-encoder reranking that blends a relevance score with the per-source authority weight.
5. LLM-driven contradiction detection between the top reranked chunks, with rule-based arbitration that surfaces the disagreement in the final answer rather than hiding it.
6. Structured JSONL logging at every stage so we can audit which sources were used and which conflicts were resolved how.

## 2. Pipeline

```
┌──────────────┐   ┌──────────────┐   ┌──────────────┐
│ docs loader  │   │ forum loader │   │ blogs loader │
│ (md headers) │   │ (thread-lvl) │   │ (recursive)  │
└──────┬───────┘   └──────┬───────┘   └──────┬───────┘
       │                  │                  │
       ▼                  ▼                  ▼
┌──────────────┐   ┌──────────────┐   ┌──────────────┐
│ BM25 + dense │   │ BM25 + dense │   │ BM25 + dense │
│  (docs idx)  │   │ (forum idx)  │   │ (blogs idx)  │
└──────┬───────┘   └──────┬───────┘   └──────┬───────┘
       │                  │                  │
       └────────────┬─────┴──────────────────┘
                    ▼
         ┌────────────────────────┐
         │   RRF fusion (k=60)    │   <- per-source weight applied here
         │   docs:1.0 blogs:0.7   │
         │   forum:0.5            │
         └──────────┬─────────────┘
                    ▼
         ┌────────────────────────┐
         │  cross-encoder rerank  │   <- + authority bias (0.15 weight)
         │  bge-reranker-base     │
         └──────────┬─────────────┘
                    ▼
         ┌────────────────────────┐
         │ conflict detection     │   <- LLM claim extraction + arbitration
         └──────────┬─────────────┘
                    ▼
         ┌────────────────────────┐
         │ answer generation      │   <- inline citations + conflict notes
         │ (Claude)               │
         └────────────────────────┘
```

## 3. Requirement-by-requirement design

### 3.1 Three data sources

`data/docs/`, `data/forum/`, `data/blogs/` host the source files. The fictional Acme Cloud corpus contains:

- **8 docs files** (auth, api reference, webhooks, workspaces, v2→v3 migration, snowflake integration, agent runtime, troubleshooting).
- **8 forum threads** (each with a question and multiple answers, some accepted, some voted down). Two threads contain *deliberately misleading* content:
  - `thread-002-rate-limits-outdated.json` claims a 200 RPM rate limit (true under v2, false under v3 — tests recency-based arbitration).
  - `thread-006-self-host-claim.json` claims you can self-host on the Pro plan (contradicts official docs — tests authority-based arbitration).
- **5 blogs** including `self-host-on-pro.md`, a community post written by a Northwind engineer that *also* contradicts the docs on self-hosting eligibility, in a more polished and persuasive form than the forum thread.

The two contradictions are intentional and let us measure whether the system surfaces them correctly.

### 3.2 Chunking strategies (one per source)

| Source | Strategy | Rationale |
|---|---|---|
| Docs | Markdown header recursive split, tracking the full `section_path` (`Authentication > API Keys > Rotation`) as metadata. Hard-flush at `max_chars=1200` even mid-section. | Docs have meaningful structural boundaries; splitting along headers preserves topical coherence and the section path gives the user actionable provenance. |
| Forum | One chunk per Q&A pair (`Q: <title>\n<question>\n\nA: <answer>`), preserving `accepted`/`votes`/`author`/`created_at` metadata. Each non-accepted answer becomes its own chunk so we don't lose minority opinions but the conflict layer can downweight them by metadata. | Threads aren't paragraphs — the unit a reader cares about is "the answer to *this* question". Treating Q and A as a single retrievable unit also gives the embedder both query-like and answer-like text, which generally lifts dense retrieval. |
| Blogs | Recursive character split (`chunk_size=1000`, `overlap=150`) with paragraph-first separators. Title kept as metadata. | Blog arguments span paragraphs; without overlap, splitting in the middle of a multi-paragraph argument breaks the chain. Recursive character splitting is a pragmatic substitute for a semantic splitter that doesn't require a warm embedder. |

Implementation: [src/multi_source_rag/ingestion/docs.py](src/multi_source_rag/ingestion/docs.py), [forum.py](src/multi_source_rag/ingestion/forum.py), [blog.py](src/multi_source_rag/ingestion/blog.py).

### 3.3 Retrieval and weighted fusion

Each source is indexed twice — a BM25 index (`rank_bm25`) and a dense Chroma collection (`sentence-transformers/all-MiniLM-L6-v2`). At query time we run six retrievers in parallel:

```
docs:bm25     docs:dense
forum:bm25    forum:dense
blogs:bm25    blogs:dense
```

Each returns a ranked list of up to `per_source_top_k=10` chunks. We fuse with **Reciprocal Rank Fusion** (RRF, k=60):

```
RRF(c) = Σ_r  weight(r) / (k + rank_r(c))
```

The fusion weight is *per-retriever*, set equal to the source's configured `weight` (docs=1.0, blogs=0.7, forum=0.5). This biases the fused list toward authoritative sources without entirely silencing the others.

**Why RRF, not weighted score sum.** BM25 scores and Chroma's cosine distances live on totally different scales (BM25 is unbounded and corpus-dependent; cosine is in [-1, 1]). Min-max normalising them per query is fragile when one retriever returns very tight scores. Rank-based fusion is scale-free and treats "top of list A + top of list B" as the unambiguous signal we want.

Implementation: [src/multi_source_rag/retrieval/hybrid.py](src/multi_source_rag/retrieval/hybrid.py), [fusion.py](src/multi_source_rag/retrieval/fusion.py).

### 3.4 Reranking

A cross-encoder (`BAAI/bge-reranker-base`) re-scores the fused top-20 against the query and keeps the top 5. The cross-encoder score is *blended* with the per-source authority:

```
final_score = cross_encoder_score + 0.15 * source_authority
```

Authorities: `docs=1.0`, `blogs=0.6`, `forum=0.3`.

**Why blend authority at rerank time, not just at fusion.** Fusion sees ranks, not scores — it can't easily express "the docs hit at rank 3 and the forum hit at rank 1 are about equally relevant, but I'd rather show the docs one." The cross-encoder gives us a comparable per-candidate score, and that's the right moment to express the authority preference.

The 0.15 coefficient is a deliberately small bias. We don't want to overpower the relevance signal — a perfectly on-topic forum answer should still beat a tangentially-related doc.

Implementation: [src/multi_source_rag/rerank/cross_encoder.py](src/multi_source_rag/rerank/cross_encoder.py).

### 3.5 Conflict handling

The hardest requirement, and the one most projects fudge. We use a two-pass process:

**Pass 1: claim extraction.** For each of the top-5 reranked chunks, an LLM call extracts up to 3 atomic factual claims as JSON. Atomic means "one verifiable sentence" — not "the gist of the paragraph". Each claim inherits the source, chunk ID, and authority of its parent chunk.

**Pass 2: contradiction detection.** All claims (typically 6–15) are concatenated and a second LLM call is asked to identify *pairs* of claims that contradict (not merely complement) one another. Output is a list of `(a_idx, b_idx, reason)` triples.

**Arbitration.** For each contradicting pair, the claim with the higher source authority wins; we record the loser with an explanation. This is deliberately simple — recency would be a sensible second-tier tiebreak for two claims of equal authority, but the corpus today doesn't surface that case.

**Surfacing.** The final answer generation prompt includes a "Known contradictions in context" block that *names* both sides and states which we trusted. The LLM is instructed to mention the disagreement in the answer rather than silently dropping the loser — we'd rather the user know that the forum disagreed than have them later find a forum post and lose trust in our answer.

Implementation: [src/multi_source_rag/conflict/detector.py](src/multi_source_rag/conflict/detector.py).

**Limitations.** Pairwise comparison is `O(n²)` in claims; with 5 chunks × 3 claims = 15 claims, we're at 105 pairs in the worst case. We hand them off in one LLM call and rely on the model to skim quickly, but at higher k this would need batching or a vector-similarity prefilter (hence the `min_pair_similarity` config knob, currently unused). Contradiction detection also has high false-negative risk for subtly framed disagreements — a forum post saying "we got it working on Pro" vs docs saying "Enterprise only" is hard for an LLM to flag because both can be literally true in different contexts.

### 3.6 Logging

[src/multi_source_rag/logging_config.py](src/multi_source_rag/logging_config.py) configures `structlog` to emit JSON lines to both stderr (for live tailing) and `logs/rag.jsonl` (for audit). Every stage logs:

- `query_received` — the query + ablation flags
- `per_source_retrieval` — per-source BM25 + dense hit counts
- `fused_retrieval` — fused result count
- `reranked` — input count, output count, top sources
- `conflict_detected` — number of claims and conflicts
- `answer_generated` — citation count, sources used, conflicts surfaced

This makes it possible to answer questions like "which sources did the system actually rely on for query X" from grep alone, and "how often does the forum win after rerank" by aggregating across many queries.

## 4. Performance analysis

The eval harness is in `eval/`. To reproduce:

```
python -m multi_source_rag.cli index
python eval/run_eval.py --condition all      # runs 4 ablations × 12 queries
python eval/analyze.py
```

Four conditions are evaluated:

| Condition | Rerank | Conflict detect | Why |
|---|---|---|---|
| `full` | ✓ | ✓ | The production configuration |
| `no_rerank` | ✗ (keeps top-5 from fusion) | ✓ | Isolates rerank's contribution |
| `no_conflict` | ✓ | ✗ | Isolates conflict-handling overhead |
| `retrieval_only` | ✗ | ✗ | Hybrid + RRF baseline |

Metrics reported:

- **Source overlap hit rate** — fraction of queries whose final citations include at least one expected source. Measures whether we found a relevant source at all.
- **Citations by source** — does the system over- or under-rely on any one source? A working hybrid should pull from all three roughly in proportion to their authority and relevance.
- **Conflict surfacing rate** — fraction of queries where ≥1 contradiction was flagged. The two planted contradictions (rate limit, self-host) mean this should be > 0; if it's zero, the detector is broken.
- **Latency** — wall-clock per stage (retrieval / rerank / conflict / generation), mean and p95.

### 4.1 Measured results (12 queries × 4 conditions, Python 3.14, CPU)

**Source overlap hit rate** — fraction of queries whose final citations include at least one expected source:

| Condition | Hit rate |
|---|---|
| `retrieval_only` | 0.750 |
| `no_rerank` | 0.750 |
| `no_conflict` | **0.917** |
| `full` | **0.917** |

Rerank lifts hit rate by **17 percentage points** (75% → 92%). Conflict detection has no effect on retrieval, as expected.

**Citations by source** — total citation count across all 12 queries:

| Condition | docs | forum | blogs |
|---|---|---|---|
| `retrieval_only` | 50 | **0** | 10 |
| `no_rerank` | 50 | **0** | 10 |
| `no_conflict` | 41 | 14 | 5 |
| `full` | 41 | 14 | 5 |

This is the most striking finding in the eval: **without reranking, the forum source is silently dropped from every answer**. RRF's weight on forum (0.5) is enough to keep forum chunks out of the top-5 once docs and blogs (weight 1.0 / 0.7) are competing. The cross-encoder is the only mechanism that surfaces forum content — and on queries like q05 ("How do other users handle webhook retries?") and q01 (key rotation), the forum genuinely had the better answer.

**Conflict surfacing rate:**

| Condition | Queries with ≥1 conflict | Mean conflicts/query |
|---|---|---|
| `full` | 3 / 12 (25%) | 0.58 |
| `no_rerank` | 5 / 12 (42%) | 0.83 |
| `no_conflict` | 0 | 0 |
| `retrieval_only` | 0 | 0 |

Two of the three `full`-condition conflict hits are on the planted cases (q02 rate limit, q12 self-host). The third is q10 (dashboard staleness), where the detector flagged two paraphrases of the same forum claim as contradicting each other — a false positive caused by claim-extraction redundancy. The `no_rerank` condition surfaces more conflicts than `full` because the top-5 contains more docs-on-docs redundancy that the LLM occasionally flags as disagreement.

**Latency (seconds, mean / p95):**

| Condition | retrieval | rerank | conflict | generation | total (sum of means) |
|---|---|---|---|---|---|
| `retrieval_only` | 0.02 / 0.03 | 0.00 | 0.00 | 6.80 / 8.70 | **6.8** |
| `no_rerank` | 0.02 / 0.03 | 0.00 | 12.09 / 16.83 | 8.10 / 11.71 | **20.2** |
| `no_conflict` | 0.02 / 0.03 | 1.49 / 1.94 | 0.00 | 7.38 / 8.51 | **8.9** |
| `full` | 0.02 / 0.03 | 1.41 / 1.41 | 12.04 / 15.29 | 7.06 / 8.40 | **20.5** |

Conflict detection dominates wall-clock — it costs more than reranking (~1.4s on CPU), retrieval (~20ms), and generation (~7s) *combined*. This is because it makes one LLM call per chunk (5×) plus one pairwise call (1) for 6 LLM round-trips per query. The next round of work should batch claim extraction into a single multi-chunk call.

### 4.2 Key findings

1. **Reranking is not an optional polish step in this architecture.** Without it, source diversity collapses to docs+blogs only. We expected rerank to fine-tune ordering; it turned out to be the gate that lets minority sources in.

2. **Authority bias in rerank pays off measurably.** With docs=1.0, forum=0.3 in the bias term, the reranker still routes forum content into the top-5 when the cross-encoder strongly favors it (q01, q05). The bias didn't crush the relevance signal — it just broke ties.

3. **The conflict detector's biggest cost is its biggest weakness.** 12s per query is unworkable for interactive use. A future revision should (a) batch claim extraction into one LLM call across all top-k chunks, and (b) run a quick same-source-paraphrase filter before pairwise comparison to suppress false positives like q10.

4. **One genuine miss: q08 ("Has anyone successfully integrated with Snowflake?").** The full pipeline retrieved 5 docs chunks and 0 forum chunks, even though the query is forum-shaped and the corpus has a relevant high-quality thread. The Snowflake docs page is so keyword-dense that the cross-encoder consistently ranks it ahead of the forum thread. This is a real failure mode for purely-keyword reranking; a fix would be a query-intent classifier that biases toward forum when the query starts with "has anyone…" or "how do other users…".

## 5. Example queries

### 5.1 Overview of all 12 queries

| ID | Question | Tests | Sources cited (full) | Conflicts | Expected hit |
|---|---|---|---|---|---|
| q01 | How do I rotate API keys without downtime? | Cross-source agreement | docs:2, forum:3 | 0 | ✓ |
| q02 | What is the rate limit for the /messages endpoint? | **Planted contradiction** | docs:3, forum:2 | **3** | ✓ |
| q03 | Why am I getting 429 errors after upgrading to v3? | Forum-led problem-solving | docs:2, forum:2, blogs:1 | 0 | ✓ |
| q04 | What changed between v2 and v3 of the SDK? | Docs primary, blog supports | docs:3, forum:1, blogs:1 | 0 | ✓ |
| q05 | How do other users handle webhook retries? | Forum-dominant | forum:2, docs:2, blogs:1 | 0 | ✓ |
| q06 | Is there a recommended pattern for batching requests? | Mixed | docs:5 | 0 | ✓ |
| q07 | How do I configure SSO with Okta? | Docs-only | docs:5 | 0 | ✓ |
| q08 | Has anyone successfully integrated with Snowflake? | Forum-led | docs:5 | 0 | ✗ (miss) |
| q09 | What is the difference between a workspace and an organization? | Definitional | docs:5 | 0 | ✓ |
| q10 | Why does my dashboard show stale data after a deploy? | Mixed | docs:3, forum:2 | **1** (false +) | ✓ |
| q11 | How should I structure prompts for tool use? | Blog-only knowledge | docs:4, blogs:1 | 0 | ✓ |
| q12 | Can I self-host the agent runtime? | **Planted contradiction** | docs:2, forum:2, blogs:1 | **3** | ✓ |

### 5.2 Showcase outputs (verbatim from `eval/results/full.jsonl`)

#### Q02 — Planted contradiction: rate limit (docs vs. stale forum)

**Question:** What is the rate limit for the /messages endpoint?

**Answer:**

> ## Rate Limit for `/messages`
>
> As of **v3**, the `/messages` endpoint allows **1,000 requests per minute (RPM) per API key**, with a **burst capacity of 2,000 requests**. The workspace-wide limit is **10× the per-key limit** (i.e., 10,000 RPM). [docs:2]
>
> ---
>
> ### ⚠️ Contradiction in Sources
>
> The forum posts [forum:3] [forum:4] claim the limit is **200 RPM** per API key with a workspace-wide cap of 2,000 RPM. However, **these figures reflect the old v2 limits**, which no longer apply. The official documentation explicitly states that v2's 200 RPM limit has been superseded by v3's 1,000 RPM limit [docs:1] [docs:2]. I trust the official documentation over the forum posts on this point.
>
> ---
>
> ### 🔑 Important Upgrade Note
>
> If you recently upgraded from v2 to v3 and are experiencing unexpected **429 (Too Many Requests)** errors, be aware that the rate-limit response headers were renamed [docs:1] *(...continues with the header rename table)*

**Behavior under test:** ✓ Correct value (1000 RPM), ✓ explicitly surfaced the stale forum claim, ✓ explained the temporal reason (v2 → v3), ✓ cited docs as the trusted source.

#### Q05 — Forum-leaning practical question

**Question:** How do other users handle webhook retries?

**Answer:**

> ## How Other Users Handle Webhook Retries
>
> ### 1. Respond Fast, Process Async
> The most commonly recommended approach is to **acknowledge the webhook immediately with a 2xx response**, then do the actual work asynchronously. […] One user reports a P99 response time of ~80ms by simply verifying the HMAC signature and enqueuing to SQS [forum:2]. Another user echoes this [forum:1].
>
> ### 2. Verify Signatures Inline (Always)
> The signature check is fast and should never be skipped. […] Reject payloads with a timestamp older than 5 minutes to prevent replay attacks [blogs:3].
>
> ### 3. Handle Idempotency
> Since Acme uses **at-least-once delivery**, duplicates will happen. A common pattern is a Redis `SETNX` on the event ID with a 24-hour TTL [blogs:3].
>
> ### 4. Dead-Letter Early for Time-Sensitive Events
> After 7 failed attempts, Acme moves events to a DLQ […]

**Behavior under test:** ✓ Pulls from all three sources naturally (forum:2, blogs:1, docs:2). Without the cross-encoder reranker this query would have surfaced zero forum content — a regression hidden by the `no_rerank` ablation result above.

#### Q12 — Planted contradiction: self-host eligibility (authority + community evidence)

**Question:** Can I self-host the agent runtime?

**Answer:**

> ## Self-Hosting the Agent Runtime
>
> **Yes, self-hosting is supported — but officially only on Enterprise plans.**
>
> According to the official documentation, self-hosting the Agent Runtime requires an **Enterprise plan** [docs:1][docs:2]. It involves deploying via Helm chart (`acme/agent-runtime >= 0.5.0`) on a Kubernetes cluster (>= 1.27), and requires a pull secret and license key issued by Acme support [docs:2].
>
> ### What about Pro plans?
>
> The context contains **contradictory information** on this point, which is worth flagging explicitly:
>
> - The official docs are unambiguous: **Enterprise only** [docs:2].
> - A blog post from Northwind Engineering describes successfully getting self-hosting enabled on a Pro plan after opening a support ticket with specific compliance justifications (SOC 2 / HIPAA-adjacent requirements) — but explicitly notes this was described by support as **"a one-off for your use case"** [blogs:3].
> - Forum responses are split: one user on Pro reports getting it working after contacting support [forum:5], while another reports being told **no** [forum:4].
>
> **My assessment:** The official documentation is the most authoritative source here [docs:2]. The Pro plan cases appear to be **special-case exceptions granted by support**, not a generally available option. You should not assume it will work on Pro without explicit approval.

**Behavior under test:** ✓ This is the showcase result. The system handles a nuanced disagreement *correctly*: it doesn't pretend the disagreement doesn't exist, doesn't pretend the docs are wrong, and doesn't pretend the community evidence is invalid. It names the parties, weighs them, and gives the user a defensible recommendation.

All 12 verbatim answers (with full citation tags and conflict notes) are in [eval/results/full.jsonl](eval/results/full.jsonl).

## 6. Lessons and tradeoffs

1. **Reranking is load-bearing, not cosmetic.** Before measurement we expected rerank to do fine-grained ordering; the ablation showed it's the only mechanism that surfaces forum content at all. Anyone deploying this kind of weighted multi-source RAG should test the no-rerank ablation explicitly — it's a quiet failure mode.

2. **Per-source indexing was worth the extra code.** A single global index can't express "weight docs higher than forum" without bolting on metadata filters or post-hoc reranking. Separate indices made the weighting first-class and made the source-coverage metric easy to compute.

3. **RRF over weighted score sum, every time.** We started prototyping with min-max normalised BM25 + cosine. Tiny score gaps in one retriever swamped large rank gaps in the other. RRF eliminates the problem.

4. **Authority bias at rerank is a knob, not a switch.** A 0.15 coefficient was chosen by feel. With a real ground-truth set, this should be tuned via grid search — but be careful not to overfit: if the eval set never contains a query the forum answers better than docs, you'll learn to ignore the forum.

5. **Conflict detection's cost is the elephant in the room.** At 12s/query, it's 60% of total latency. The pairwise model is also prone to false positives on near-duplicate paraphrases (the q10 case). Two fixes for a v2: batch claim extraction into a single LLM call, and dedupe near-identical claims with a cheap embedding similarity check before pairwise comparison.

6. **Bugs we hit during build that you'll probably hit too.**
   - Chunk ID collision: hashing only the first 64 chars of a chunk's text gives the same ID to two forum answers whose questions share a title. Fix: hash the full text.
   - JSON parsing from Claude is fragile. Don't assume the model returns bare JSON — strip code fences and fall back gracefully when keys are missing.
   - Windows console encoding (cp1252) chokes on the emoji and box-drawing characters the LLM emits. `sys.stdout.reconfigure(encoding="utf-8")` at CLI entry fixes it.

## 7. Repository layout

See `README.md` for the full layout. The most important files:

- [src/multi_source_rag/pipeline.py](src/multi_source_rag/pipeline.py) — orchestration
- [src/multi_source_rag/retrieval/fusion.py](src/multi_source_rag/retrieval/fusion.py) — RRF
- [src/multi_source_rag/conflict/detector.py](src/multi_source_rag/conflict/detector.py) — the interesting bit
- [eval/run_eval.py](eval/run_eval.py) + [eval/analyze.py](eval/analyze.py) — performance harness
- [config.yaml](config.yaml) — all tunables in one place
