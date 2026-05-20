# Workspaces and Organizations

Acme Cloud has two levels of grouping: **organizations** and **workspaces**.

## Organization

An organization is the top-level billing and identity entity. It owns:

- The billing relationship (one invoice per org)
- SSO configuration (one IdP per org, applies to all workspaces)
- The list of workspaces
- Org-level admins (can manage all workspaces)

You typically have one organization per company.

## Workspace

A workspace is the unit of data isolation. Each workspace has:

- Its own API keys, completely isolated from other workspaces
- Its own webhook configuration
- Its own member list with workspace-level roles (admin / writer / reader)
- Its own dashboard view

A common pattern is one workspace per environment (`prod`, `staging`, `dev`) inside a single organization.

## Choosing the right structure

- **Multiple business units sharing one company**: one organization, one workspace per business unit.
- **Per-environment isolation**: one organization, one workspace per environment.
- **Strict data isolation between customers (e.g. multi-tenant SaaS)**: one workspace per customer; use the management API to provision them programmatically.

Data does not flow between workspaces by default. To copy configuration (e.g. webhook routes) from one workspace to another, use `acme config export | acme config import --workspace <target>`.
