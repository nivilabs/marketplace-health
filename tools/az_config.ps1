# tools/az_config.ps1
#
# ══════════════════════════════════════════════════════════════════════════════
#  Marketplace Health Plan Finder — Central Azure Configuration
#  Dot-source this file at the top of every az_*.ps1 script:
#
#    . "$PSScriptRoot\az_config.ps1"
#
#  This is the SINGLE place to update Azure resource names, subscription,
#  tenant, and URLs. No script should hardcode these values directly.
#
#  Same subscription/resource group/ACR/environment as calendar-ocr — this
#  project's Container App (planfinder-api) is a separate service inside
#  that shared infrastructure, not a separate Azure footprint.
# ══════════════════════════════════════════════════════════════════════════════

# ── Subscription & Tenant ─────────────────────────────────────────────────────
$AZ_SUBSCRIPTION_ID = "REDACTED-SUBSCRIPTION-ID"   # kmr@nivilabs.ai
$AZ_TENANT_ID       = "REDACTED-TENANT-ID"   # kmrnivilabs.onmicrosoft.com

# ── Resource Group & Location ─────────────────────────────────────────────────
$AZ_RESOURCE_GROUP  = "nivilabs-ocr-rg"
$AZ_LOCATION        = "eastus"

# ── Container Registry ────────────────────────────────────────────────────────
$AZ_ACR_NAME        = "nividockeracr"
$AZ_ACR_SERVER      = "nividockeracr.azurecr.io"

# ── Container App ─────────────────────────────────────────────────────────────
$AZ_APP_NAME        = "planfinder-api"
$AZ_IMAGE_NAME      = "planfinder-api"
$AZ_ENV_NAME        = "nivilabs-ocr-env"
$AZ_HEALTH_URL      = "https://planfinder-api.icyfield-2a04cd4a.eastus.azurecontainerapps.io"

# ── Key Vault ──────────────────────────────────────────────────────────────────
$AZ_KEYVAULT_NAME   = "nivilabs-ocr-kv"
$AZ_KEYVAULT_URL    = "https://nivilabs-ocr-kv.vault.azure.net/"

# ── Enforce correct subscription ──────────────────────────────────────────────
# Silently switch to nivilabs subscription on every script run.
# Prevents accidental deploys to personal (rao.k.madhu@gmail.com) account.
$_current = az account show --query id -o tsv 2>$null
if ($_current -ne $AZ_SUBSCRIPTION_ID) {
    Write-Host "  ⚙ Switching to nivilabs subscription ($AZ_SUBSCRIPTION_ID)..." -ForegroundColor DarkGray
    az account set --subscription $AZ_SUBSCRIPTION_ID
    if ($LASTEXITCODE -ne 0) {
        Write-Host "  ✗ Failed to switch subscription. Run: az login --tenant $AZ_TENANT_ID" -ForegroundColor Red
        exit 1
    }
    Write-Host "  ✓ Subscription set to kmr@nivilabs.ai" -ForegroundColor DarkGray
} else {
    Write-Host "  ✓ Already on nivilabs subscription : $AZ_SUBSCRIPTION_ID associated with kmr@nivilabs.ai" -ForegroundColor DarkGray
}

## Take care of warnings about unused variables
$null = $AZ_SUBSCRIPTION_ID
$null = $AZ_TENANT_ID
$null = $AZ_RESOURCE_GROUP
$null = $AZ_LOCATION
$null = $AZ_ACR_NAME
$null = $AZ_ACR_SERVER
$null = $AZ_APP_NAME
$null = $AZ_IMAGE_NAME
$null = $AZ_ENV_NAME
$null = $AZ_HEALTH_URL
$null = $AZ_KEYVAULT_NAME
$null = $AZ_KEYVAULT_URL
