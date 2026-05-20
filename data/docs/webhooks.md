# Webhooks

Webhooks deliver events from Acme to your endpoint over HTTPS.

## Configuration

Register a webhook URL via the dashboard or:

```
acme webhooks create --url https://example.com/hook --events message.created,message.failed
```

Endpoints must respond with a 2xx status within **10 seconds** to be considered successful.

## Retries

Acme retries failed deliveries with exponential backoff. The default schedule:

| Attempt | Delay after previous |
|---|---|
| 1 (initial) | — |
| 2 | 30s |
| 3 | 2m |
| 4 | 10m |
| 5 | 1h |
| 6 | 6h |
| 7 (final) | 24h |

After 7 failed attempts, the event is moved to the dead-letter queue (DLQ) and a `webhook.dead_lettered` event is emitted to all *other* registered webhooks.

You can replay events from the DLQ for up to 30 days via the dashboard or `acme webhooks replay <event-id>`.

## Signature verification

Every webhook request includes `Acme-Signature: t=<timestamp>,v1=<hmac>`. Verify it by computing `HMAC-SHA256(secret, "<timestamp>.<raw-body>")`. Reject requests where the timestamp is more than 5 minutes old to prevent replay attacks.
