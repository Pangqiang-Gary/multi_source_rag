# Troubleshooting

## 429 errors after v3 upgrade

The most common cause: your client reads the old `X-RateLimit-Remaining` header. After the v3 rename to `Acme-RateLimit-Remaining`, the old header is absent — clients that interpret missing headers as "unlimited" will burst past the (much higher) v3 limit.

**Fix**: update header parsing per the [migration guide](migration-v2-to-v3.md). The v3 limit is 1000 RPM / 2000 burst per API key — well above the v2 limit, so once your client respects the new headers, you should see *fewer* 429s than on v2.

Other causes:

- **Multiple processes sharing one key**: each process counts toward the same per-key bucket. Either issue separate keys or coordinate via a shared rate-limiter.
- **Retries on 429**: aggressive retry storms amplify the problem. Honor the `Retry-After` header.

## Dashboard shows stale data after a deploy

The dashboard pulls from a materialized view that refreshes every 60 seconds; immediately after a deploy you may see a one- to two-minute lag.

If staleness persists beyond 5 minutes, the most common cause is a **stuck Snowpipe**. Check Settings → Destinations → Snowflake → "Pipe status". If status is `STALLED`, re-run the integration health check; if the issue persists, contact support with the pipe ID.

A less common cause is browser-side caching of the dashboard bundle after a frontend deploy. Hard-refresh (Ctrl-Shift-R) to clear.

## Webhook receiver is returning 200 but events are missing

Check the signature. If your endpoint accepts the body but signature verification fails, Acme treats the delivery as failed and retries. Look for `webhook.signature_invalid` events in the audit log.

## "Workspace not found" after migration

Workspace IDs changed shape in v3 (UUID → ULID). Both shapes are still accepted as input, but if your client stores them as fixed-length 36-character strings, ULIDs (26 chars) will be silently truncated. Store IDs as variable-length strings.
