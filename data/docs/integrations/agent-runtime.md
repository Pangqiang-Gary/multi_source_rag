# Agent Runtime

The Acme Agent Runtime executes tool-using agents in a managed sandbox. It's available as a hosted service or, on Enterprise plans, as a self-hosted deployment.

## Hosted

Hosted runtime is available on all paid plans (Pro, Team, Enterprise). No setup required — just call `/v3/agents/run` with a configured agent.

## Self-hosted

**Self-hosting the runtime is available on Enterprise plans only.** It requires:

- A Kubernetes cluster (>= 1.27) with at least 16 vCPU available
- Acme Helm chart `acme/agent-runtime` (>= 0.5.0)
- A pull secret for the Acme container registry (issued by support)
- An outbound connection to `control.acme.cloud:443` for agent definition sync

```
helm repo add acme https://charts.acme.cloud
helm install acme-runtime acme/agent-runtime \
  --set licenseKey=<your-license-key> \
  --set imagePullSecret=<secret-name>
```

The runtime registers itself with the Acme control plane on startup. Agents submitted via `/v3/agents/run --runtime <your-runtime-id>` will be executed locally.

### Air-gapped deployments

For environments with no outbound connectivity, contact support for an offline bundle. Agent definitions must be synced manually via signed config files.

## Differences between hosted and self-hosted

| | Hosted | Self-hosted |
|---|---|---|
| Plans | Pro, Team, Enterprise | Enterprise only |
| Tool execution | Acme sandbox | Your cluster |
| Outbound network | Acme egress | Your egress (you control) |
| Compliance | SOC 2, HIPAA available | Inherits your cluster's posture |
| Updates | Automatic | `helm upgrade` |
