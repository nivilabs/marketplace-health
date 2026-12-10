"""Resolve the CMS Marketplace API key.

Production: read secret `CMS_API_KEY_SECRET` (default "planfinder-cms-api-key")
from Google Secret Manager in project `SECRETS_PROJECT` (defaults to this
service's own project), using the Cloud Run service's own attached service
account (no key file needed). Replaced Azure Key Vault in the GCP migration
(calendar-ocr's ADR-027).

Local dev: fall back to the `CMS_API_KEY` env var (from the gitignored .env),
so developers don't need Secret Manager access.

Resolved once and cached for the process lifetime; on rotation the app is
restarted (see docs/cms-api-key.md), so no in-process refresh is needed.
"""

import os
from functools import lru_cache


@lru_cache(maxsize=1)
def get_cms_api_key() -> str:
    # Local dev / explicit override wins, so a developer can run without Secret
    # Manager access.
    env_key = os.environ.get("CMS_API_KEY")
    if env_key:
        return env_key

    project = os.environ.get("SECRETS_PROJECT")
    secret_name = os.environ.get("CMS_API_KEY_SECRET", "planfinder-cms-api-key")
    if not project:
        raise RuntimeError(
            "No CMS API key: set CMS_API_KEY (local) or SECRETS_PROJECT (prod). "
            "See docs/cms-api-key.md."
        )

    # Imported lazily so local dev (env-var path) doesn't require the google-cloud
    # package to be importable, and so startup doesn't pay the import cost unless needed.
    from google.cloud import secretmanager

    client = secretmanager.SecretManagerServiceClient()
    name = f"projects/{project}/secrets/{secret_name}/versions/latest"
    return client.access_secret_version(request={"name": name}).payload.data.decode("utf-8")
