# Migrating from v2 to v3

Acme API v3 launched on 2025-09-15 and v2 was retired on 2025-12-01. This guide covers the breaking changes.

## Breaking changes

### 1. Rate limits raised, but headers renamed

The `/messages` endpoint went from 200 RPM (v2) to 1000 RPM (v3). However, the rate-limit response headers were renamed:

| v2 | v3 |
|---|---|
| `X-RateLimit-Remaining` | `Acme-RateLimit-Remaining` |
| `X-RateLimit-Reset` | `Acme-RateLimit-Reset` |

Clients that read the v2 header names will silently see `None` and may interpret it as "no limit", causing them to overrun. **This is the most common cause of post-upgrade 429s.**

### 2. Batch size cap raised

v2 capped batches at 100 messages; v3 allows up to 500. Existing v2 clients work unchanged; you only need to opt in to larger batches.

### 3. Webhook payload schema

The `event` field is now nested under `data.event` (it used to be top-level). A compatibility flag `compat: "v2"` will keep the old shape, but it's deprecated and will be removed in v4.

```
POST /v3/webhooks/register
{ "url": "...", "events": [...], "compat": "v2" }
```

### 4. Workspace IDs

Workspace IDs are now ULIDs (`01HK...`) instead of UUIDs. The dashboard and CLI continue to accept either form; API responses always return the ULID.

## Non-breaking changes

- Tool-use API (new in v3) — see the `/tools` endpoint.
- Snowflake destination — moved to GA.
- Agent runtime — see [Agent runtime](integrations/agent-runtime.md).

## Migration checklist

1. Update SDK to `>=3.0.0`.
2. Update header names where you read rate-limit info.
3. Decide whether to opt into 500-message batches.
4. Drop the `compat: "v2"` flag from webhook registrations once your consumer handles the new shape.
