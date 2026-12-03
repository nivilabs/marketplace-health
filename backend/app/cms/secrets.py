"""Resolve the CMS Marketplace API key.

Production: read secret `CMS_API_KEY_SECRET` (default "planfinder-cms-api-key")
from Azure Key Vault at `AZURE_KEYVAULT_URL`, using the Container App's
managed identity (DefaultAzureCredential).

Local dev: fall back to the `CMS_API_KEY` env var (from the gitignored .env),
so developers don't need Key Vault access.

Resolved once and cached for the process lifetime; on rotation the app is
restarted (see docs/cms-api-key.md), so no in-process refresh is needed.
"""

import os
from functools import lru_cache


@lru_cache(maxsize=1)
def get_cms_api_key() -> str:
    # Local dev / explicit override wins, so a developer can run without vault access.
    env_key = os.environ.get("CMS_API_KEY")
    if env_key:
        return env_key

    vault_url = os.environ.get("AZURE_KEYVAULT_URL")
    secret_name = os.environ.get("CMS_API_KEY_SECRET", "planfinder-cms-api-key")
    if not vault_url:
        raise RuntimeError(
            "No CMS API key: set CMS_API_KEY (local) or AZURE_KEYVAULT_URL (prod). "
            "See docs/cms-api-key.md."
        )

    # Imported lazily so local dev (env-var path) doesn't require the azure packages
    # to be importable, and so startup doesn't pay the import cost unless needed.
    from azure.identity import DefaultAzureCredential
    from azure.keyvault.secrets import SecretClient

    client = SecretClient(vault_url=vault_url, credential=DefaultAzureCredential())
    return client.get_secret(secret_name).value
