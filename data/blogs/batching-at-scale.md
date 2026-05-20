# Batching /messages at scale: what we learned running 400M events/day

*Published 2025-11-30 by Priya Subramanian, Staff Engineer at Northwind*

We've been pushing about 400 million events per day through Acme for the last quarter. Here's what we learned about batching.

## The naive approach

We started with one-message-per-request — clean, simple, and obviously wrong at any volume. At our peak rate of about 4,800 events/sec, we needed roughly 50 API keys just to stay under the v2 rate limit. The keys felt like state we shouldn't be managing.

## First pass: batch by count

Switching to fixed-size batches of 100 (the v2 cap) collapsed our key count to one per pipeline. But we noticed two problems:

1. **Tail latency suffered**. Events at the back of a batch waited for 99 others to accumulate. For our SLO of "delivered within 10s" we needed something smarter.
2. **Memory pressure**. We were buffering 100 events × ~12KB each = ~1.2MB per pipeline, and we had ~40 pipelines.

## Second pass: time-bounded batching

We replaced "batch by count" with "batch by time or by count, whichever comes first":

```python
async def flush_loop(queue, max_size=200, max_age_ms=500):
    while True:
        batch = await collect(queue, max_size=max_size, max_age_ms=max_age_ms)
        if batch:
            await acme.messages.send(batch)
```

500ms felt like the right tradeoff for our SLO. Some pipelines use 100ms; others use 2s. The point is to make it tunable per pipeline.

## v3: rethinking the limits

When v3 raised the cap to 500 messages per request, we ran benchmarks. **The headline result: throughput plateaus around 200 messages per batch.** Beyond that, the gain from fewer requests is offset by per-message validation cost on the server side.

For our pipelines that care about latency, we stayed at 200. For backfill jobs that run once a quarter and just need to move data fast, we cranked it to 500 and shaved about 30% off wall-clock time.

## Things that bit us

- **Validation isn't free**. The server validates every message in the batch before accepting any of them. If your producer emits a malformed payload, you can fail a whole batch on one bad apple. We added pre-validation on the client.
- **Retry semantics on partial failure**. v3's per-message status array is great, but you have to *use* it — naive code that retries the whole batch on a partial failure will create duplicates and double-bill your throughput.
- **JSON encoding cost**. Don't underestimate this. `json.dumps` on a 500-event batch was 40ms; `orjson.dumps` was 4ms.

## TLDR

- Batch by time *or* count, not just count.
- 200 is the sweet spot for latency-sensitive pipelines; 500 only for backfills.
- Use orjson (or your language's equivalent fast encoder).
- Handle partial failures with the status array.
