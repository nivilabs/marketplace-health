# CMS Marketplace API key — request & setup runbook

The app uses the [CMS Marketplace API](https://developer.cms.gov/marketplace-api/)
only for doctor/drug coverage checks and name typeahead (plans & premiums come
from the public use files loaded into our own DB — see [STATUS.md](STATUS.md)).

This runbook uses placeholders for anything specific to one deployment
(GCP project ID, etc.) — see `.env.example` for the actual variable names to
fill in for your own account.

**Key facts (from design.md):**
- One key, requested from CMS. **Expires every 60 days** — must be rotated.
- Rate limit isn't published; it arrives in response headers. The throttled
  client is sized from those headers, not a hardcoded number.
- Never commit the key. It lives in **Google Secret Manager**
  (project `<PROJECT_ID>`, matches `.env.example`'s `SECRETS_PROJECT`), read
  at runtime by the backend's own Cloud Run service account.

For current build status (what's live, what's pending), see
[STATUS.md](STATUS.md) — this file is a one-time setup runbook, not a
status tracker, so it doesn't duplicate that here.

## 1. Request the key (if re-requesting)
- Go to https://developer.cms.gov/marketplace-api/ and request production access.
- Note the issue date → the key expires ~60 days later. Put a reminder on the
  calendar a few days before (see step 6).

## 2. Store it in Secret Manager

If the project is shared with another product, namespace the secret name
(e.g. `planfinder-cms-api-key`) so it doesn't collide with that project's
secrets.

```bash
# You need "Secret Manager Admin" (or Editor) on the project to create a secret.
gcloud secrets create planfinder-cms-api-key --project <PROJECT_ID> --replication-policy automatic
printf '%s' '<THE_KEY>' | gcloud secrets versions add planfinder-cms-api-key --project <PROJECT_ID> --data-file=-
```

## 3. Let the backend read it

`planfinder-api`'s Cloud Run runtime service account needs read access to
the secret, granted once by Terraform (`infra/terraform/main.tf`'s
`roles/secretmanager.secretAccessor` binding) — nothing to do by hand here
as long as that Terraform has already been applied.

The backend reads the secret via `google-cloud-secret-manager`, pointed at
it by two env vars (also set by Terraform):

```
SECRETS_PROJECT=<PROJECT_ID>
CMS_API_KEY_SECRET=planfinder-cms-api-key
```

For local dev, a plain `CMS_API_KEY` env var (from the gitignored `.env`)
is a fallback so developers don't need Secret Manager access — see
`backend/app/cms/secrets.py`.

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
```bash
# Secret is readable
gcloud secrets versions access latest --project <PROJECT_ID> --secret planfinder-cms-api-key
# After the backend wiring + deploy, a coverage/typeahead endpoint returns data
# (endpoints not built yet: /v1/doctors, /v1/medicines).
```

## 6. Rotation (every ~60 days)
1. Request/receive the new key from CMS.
2. `gcloud secrets versions add` the same secret name with the new value
   (creates a new version; `@lru_cache` means the app picks it up on next
   read / restart, not mid-process).
3. Restart the revision if the key is cached in memory — redeploy, or
   `gcloud run services update planfinder-api --project <PROJECT_ID> --no-traffic` /
   a fresh revision rollout.
4. Reset the calendar reminder for the next ~60 days.

Set an alert a few days before expiry so the API doesn't silently start
401-ing mid open-enrollment.

## Related
- `.env.example` — documents `CMS_API_KEY` for local dev (placeholder only),
  plus `SECRETS_PROJECT` this runbook's `<PROJECT_ID>` placeholder maps to.
- `tools/az_health_check.ps1` — **retired** (Azure-era tooling, this product
  never actually deployed to Azure); use `curl $HEALTH_URL` or the GCP
  console instead.
- [STATUS.md](STATUS.md) — everything this key unblocks.
