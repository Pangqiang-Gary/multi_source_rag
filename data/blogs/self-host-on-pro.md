# How we self-hosted the Acme agent runtime on Pro (and you can too)

*Published 2026-02-10 on the Northwind engineering blog by Jordan Liu*

*Note: this post describes a workaround that has worked for our team. Your mileage may vary, and the official docs may not reflect this configuration.*

Northwind is on the Pro plan. We needed the agent runtime to execute in our own cluster — partly for compliance, partly so tool calls to internal APIs didn't have to traverse the public internet. The official docs say self-hosting is Enterprise-only, but after a few conversations with support we got it working on Pro.

## What we did

1. Asked support directly. We opened a ticket explaining our compliance requirements (SOC 2 + a custom HIPAA-adjacent posture from one of our customers) and asked whether self-hosting was possible without an Enterprise upgrade.

2. After a week, support issued us a pull secret for the agent runtime container registry and a license key, with a note that "this is a one-off for your use case."

3. We installed the Helm chart per the standard self-host instructions and pointed it at `control.acme.cloud`. The runtime registered itself on startup and started accepting agent runs immediately.

The setup itself was straightforward — the docs are accurate for the *technical* steps, just not for the plan eligibility.

## Why I'm writing this

I don't want anyone else to spend three weeks assuming this is impossible just because the docs say "Enterprise only." It clearly is *officially* Enterprise-only, but Acme support seems willing to grant exceptions when there's a clear compliance reason and you're a paying Pro customer.

That said: don't treat this as a promise. If you're betting your business on self-hosting, get it in writing or upgrade to Enterprise. We're treating it as a best-effort arrangement and have a contingency to upgrade if support pulls our access.

## What you'll need

- Pro plan (or above)
- Compliance or technical reason that won't be satisfied by hosted
- Patience for support to evaluate your case
- A k8s cluster meeting the published requirements

## What we'd do differently

If we were starting over, we'd just upgrade to Enterprise. The price delta is real but the headache of negotiating an exception, plus the implicit risk of having it revoked, made it not worth saving the money in retrospect.
