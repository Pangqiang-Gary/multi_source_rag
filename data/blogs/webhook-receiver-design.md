# Designing a webhook receiver that doesn't fall over

*Published 2025-12-05 on the Acme engineering blog*

We hear "our webhooks keep retrying and we don't know why" from new customers more than any other class of question. Almost always, the root cause is that the receiver is doing too much work synchronously. Here's the pattern that scales.

## The 10-second SLA isn't your work budget

Acme considers a delivery successful if your endpoint returns 2xx within 10 seconds. New users see "10 seconds" and think "great, that's plenty of time to do the work." It isn't. The 10-second budget is the *ack* budget, not the *processing* budget. The pattern that scales:

```
receive HTTP request
  └─ verify HMAC signature       (~1ms)
  └─ enqueue raw event to SQS    (~50ms)
  └─ return 200                  (total: ~60ms)
```

Then a separate worker pool drains the queue and does the actual work. If a downstream service is slow, the queue absorbs the backpressure; your receiver stays fast and Acme stops retrying.

## Verify signatures inline, always

The signature check is fast and the consequences of skipping it are bad. Compute `HMAC-SHA256(secret, "<timestamp>.<raw-body>")` and compare against the `v1=` value in the `Acme-Signature` header. Reject if the timestamp is more than 5 minutes old — this prevents replay attacks if a webhook payload ever leaks.

Don't store secrets in code. They go in your secret manager, alongside your other credentials.

## Idempotency

Acme's webhook delivery is at-least-once. You will receive duplicates. The cheapest way to dedupe: a Redis SETNX on the event ID with a 24h TTL. If the key already exists, return 200 and skip processing. Failure mode if Redis is unavailable: process the duplicate. That's almost always preferable to losing the event.

## Dead-letter handling

After 7 failed attempts (default retry schedule), Acme moves the event to its DLQ. You have 30 days to replay it. We recommend:

- A dashboard tile that shows DLQ depth — non-zero values should be alerts.
- A weekly review of what's in the DLQ. Patterns there tell you about producer bugs you didn't notice.
- A "fast-fail" tier of events where you don't want retries: configure those endpoints with `max_retries: 1` so they go to the DLQ immediately and your team triages them within an hour, not 38 hours.

## Don't retry retries

A common anti-pattern: the receiver implements its own retry-on-failure loop *inside* the 10-second window. This burns the budget you have for acking and produces compound retry storms. Fail fast, let Acme retry, log the failure.
