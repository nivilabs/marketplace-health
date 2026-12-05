# CMS Marketplace API key — request & setup runbook

The app uses the [CMS Marketplace API](https://developer.cms.gov/marketplace-api/)
only for doctor/drug coverage checks and name typeahead (plans & premiums come
from the public use files loaded into our own DB — see [STATUS.md](STATUS.md)).

This runbook uses placeholders for anything specific to one deployment
(resource group, Key Vault name, etc.) — see `.env.example` for the actual
variable names to fill in for your own Azure account.

**Key facts (from design.md):**
- One key, requested from CMS. **Expires every 60 days** — must be rotated.
- Rate limit isn't published; it arrives in response headers. The throttled
  client is sized from those headers, not a hardcoded number.
- Never commit the key. It lives in **Azure Key Vault** (`<KEYVAULT_NAME>`,
  matches `.env.example`'s `AZURE_KEYVAULT_URL`), read at runtime by the
  backend's managed identity.

For current build status (what's live, what's pending), see
[STATUS.md](STATUS.md) — this file is a one-time setup runbook, not a
status tracker, so it doesn't duplicate that here.

## 1. Request the key (if re-requesting)
- Go to https://developer.cms.gov/marketplace-api/ and request production access.
- Note the issue date → the key expires ~60 days later. Put a reminder on the
  calendar a few days before (see step 6).

## 2. Store it in Key Vault

Your Key Vault should use **RBAC authorization** (not access policies). If
the vault is shared with another project, namespace the secret name (e.g.
`planfinder-cms-api-key`) so it doesn't collide with that project's secrets.

```powershell
# You need "Key Vault Secrets Officer" on the vault to write a secret.
az keyvault secret set `
  --vault-name <KEYVAULT_NAME> `
  --name planfinder-cms-api-key `
  --value "<THE_KEY>"
```

## 3. Let the backend read it

`planfinder-api` has a **system-assigned managed identity**. Grant it read
access to the vault's secrets, once:

```powershell
$principalId = az containerapp show --name planfinder-api --resource-group <RESOURCE_GROUP> `
  --query identity.principalId -o tsv
$kvId = az keyvault show --name <KEYVAULT_NAME> --query id -o tsv
az role assignment create `
  --assignee $principalId `
  --role "Key Vault Secrets User" `
  --scope $kvId
```

Then point the backend at the vault via an env var (the code reads the secret
via `azure-identity` / `azure-keyvault-secrets`):

```powershell
az containerapp update --name planfinder-api --resource-group <RESOURCE_GROUP> `
  --set-env-vars "AZURE_KEYVAULT_URL=https://<KEYVAULT_NAME>.vault.azure.net/" `
                 "CMS_API_KEY_SECRET=planfinder-cms-api-key"
```

> Backend code to add (not built yet): on startup, read `CMS_API_KEY_SECRET`
> from `AZURE_KEYVAULT_URL` using `DefaultAzureCredential`. Add
> `azure-identity` + `azure-keyvault-secrets` to `backend/requirements.txt`.
> For local dev, allow a plain `CMS_API_KEY` env var (from the gitignored
> `.env`) as a fallback so developers don't need vault access.

## 4. The throttled client (design.md "Handling the API rate limit")

All CMS calls go through ONE shared outbound client:
- Token bucket sized from the remaining-quota response headers.
- Exponential backoff + jitter on 429.
- Request merging (identical in-flight calls share one answer).
- Batched coverage calls (many plan IDs / NPIs / RxCUIs per request).
- 24-hour cache of coverage answers (public facts, not personal data).
- Graceful slowdown: results render immediately; unfinished checks show
  "Checking…" and fill in.

Operational rules: use ONE key (never spread traffic across keys to dodge the
limit); ask CMS for a higher limit ahead of open enrollment.

## 5. Verify
```powershell
# Secret is readable
az keyvault secret show --vault-name <KEYVAULT_NAME> --name planfinder-cms-api-key --query "name" -o tsv
# After the backend wiring + deploy, a coverage/typeahead endpoint returns data
# (endpoints not built yet: /v1/doctors, /v1/medicines).
```

## 6. Rotation (every ~60 days)
1. Request/receive the new key from CMS.
2. `az keyvault secret set` the same secret name with the new value (creates a
   new version; the app picks it up on next read / restart).
3. Restart the revision if the key is cached in memory:
   `az containerapp revision restart ...` (or just redeploy).
4. Reset the calendar reminder for the next ~60 days.

Set an alert a few days before expiry so the API doesn't silently start
401-ing mid open-enrollment.

## Related
- `.env.example` — documents `CMS_API_KEY` for local dev (placeholder only),
  plus the Azure variable names (`RESOURCE_GROUP`, `AZURE_KEYVAULT_URL`, etc.)
  this runbook's placeholders map to.
- `tools/az_health_check.ps1` — backend health; extend to probe a CMS-backed
  endpoint once one exists.
- [STATUS.md](STATUS.md) — everything this key unblocks.
