# Authentication

Acme Cloud uses API keys for server-to-server access and SSO for human users.

## API Keys

Every workspace can issue up to 25 API keys. Keys are scoped to a single workspace and inherit the role of the user who created them.

### Creating a key

Use the dashboard (Settings → API Keys → New Key) or the CLI:

```
acme keys create --name "prod-ingest" --role writer
```

### Rotation

API keys support **zero-downtime rotation** via overlapping validity windows. To rotate without dropping requests:

```
acme keys rotate <key-id> --grace 24h
```

The old key remains valid for 24 hours after rotation, giving deployments time to pick up the new key. Maximum grace period is **7 days**. After the grace window expires, the old key is permanently revoked.

If you must rotate immediately (e.g. suspected leak), use `--grace 0` — this revokes the old key the moment the new one is issued.

### Revocation

```
acme keys revoke <key-id>
```

Revocation is immediate and irreversible.

## SSO

Acme Cloud supports SAML 2.0 SSO. Okta, Azure AD, and Google Workspace have one-click setup; any SAML 2.0 IdP works via manual configuration.

### Configuring Okta

1. In Acme: Settings → SSO → "Configure Okta". Copy the ACS URL and Entity ID.
2. In Okta: Create a new SAML 2.0 application, paste the ACS URL and Entity ID, and grant access to the relevant Okta groups.
3. In Acme: paste the Okta IdP metadata URL and click Verify. A test login is required before SSO becomes mandatory for the workspace.
4. (Optional) Enable SCIM provisioning to auto-create users on first login.

SSO is available on Team plans and above. Enterprise plans additionally support SSO enforcement (block password login).
