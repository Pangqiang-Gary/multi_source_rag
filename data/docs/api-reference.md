# API Reference

Base URL: `https://api.acme.cloud/v3`

## /messages

The `/messages` endpoint is the primary entry point for sending data into Acme.

### Request

```
POST /v3/messages
Authorization: Bearer <api-key>
Content-Type: application/json
```

Body:

```json
{
  "messages": [
    { "id": "evt-1", "payload": { ... } }
  ]
}
```

### Rate limits

As of v3, the `/messages` endpoint allows **1000 requests per minute per API key**, with a burst capacity of 2000. Workspace-wide limits are 10× the per-key limit.

Older v2 limits (200 RPM) no longer apply; if you're seeing 429s after upgrading, see [Troubleshooting → 429 after v3 upgrade](troubleshooting.md).

### Batching

You can include up to **500 messages** in a single request. Batching is strongly recommended for high-throughput pipelines — a single batched request counts as one toward the rate limit regardless of how many messages it carries.

```
POST /v3/messages
{ "messages": [ {...}, {...}, ... 500 items ... ] }
```

The response is a per-message status array; partial failures do not fail the whole batch.

## /webhooks

See [Webhooks](webhooks.md) for configuration and retry semantics.

## Versioning

Acme uses URL-based versioning. v2 was retired on 2025-12-01; only v3 is supported.
