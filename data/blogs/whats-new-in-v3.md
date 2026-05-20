# What's new in Acme v3

*Published 2025-09-15 on the Acme engineering blog by the Acme team*

After 14 months of beta, we're shipping Acme v3 today. Here's what changed and why.

## Throughput, throughput, throughput

The headline change is throughput. The v2 rate limit of 200 RPM per API key was a bottleneck for customers running modern, distributed pipelines — they were either burning keys on horizontal sharding or coordinating client-side limiters that felt like fighting the platform.

v3 raises the per-key limit to **1000 RPM with a 2000-burst capacity**, and the workspace-wide limit to **10× that** (so 10,000 RPM at steady state per workspace). For 95% of customers, this means you can collapse multi-key fan-outs back into a single key.

We also raised the batch size cap from 100 to **500 messages per request**. Combined with the new limit, the theoretical ceiling is 500,000 messages per minute per key — about 8.3k events per second. We've validated up to that in our load tests.

## The header change that's biting people

While we were redesigning the rate-limiter, we also renamed the response headers from `X-RateLimit-*` to `Acme-RateLimit-*`. The motivation was vendor neutrality (the `X-` prefix is discouraged by RFC 6648), and we figured most clients would either use our SDK or update with the rest of the migration.

In retrospect we should have shipped a deprecation period with both names. The single biggest source of "v3 broke us" tickets is customers whose custom rate-limit clients silently read `None` from the old header name and burst right past 1000 RPM. **If you're getting 429s after upgrading, this is almost certainly the cause** — see the troubleshooting doc.

## Tool use and the agents API

v3 ships the new `/tools` and `/agents` endpoints. The short version: you can define a tool (JSON schema in, output back), register it with an agent, and let the agent decide when to call it. The agent runtime executes tools in a managed sandbox — or, on Enterprise, in your own cluster.

We'll write a dedicated post on prompt structure for tool use; it's its own essay.

## What's deprecated

- v2 is retired on 2025-12-01. Hard sunset, no extension.
- The `compat: "v2"` flag on webhook registrations will be removed in v4.
- UUID-shaped workspace IDs are still accepted on input but no longer returned anywhere.

## What's next

v3.1 (Q1 2026) will add streaming responses on `/messages` and native idempotency keys. We'll also publish migration tooling that statically detects v2 header reads in your codebase.
