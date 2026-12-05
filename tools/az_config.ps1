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
#  Nothing here is hardcoded — this repo is public, and every value below is
#  specific to one deployment's own Azure account/resources. Set the
#  corresponding env vars (see .env.example) in your shell before running
#  any az_*.ps1 script; this file just reads them into the $AZ_* names the
#  other scripts use.
# ══════════════════════════════════════════════════════════════════════════════

$AZ_SUBSCRIPTION_ID = $env:AZURE_SUBSCRIPTION_ID
$AZ_TENANT_ID       = $env:AZURE_TENANT_ID
$AZ_RESOURCE_GROUP  = $env:RESOURCE_GROUP
$AZ_ACR_NAME        = $env:ACR_NAME
$AZ_ACR_SERVER      = $env:ACR_SERVER
$AZ_ENV_NAME        = $env:CONTAINERAPP_ENV
$AZ_KEYVAULT_URL    = $env:AZURE_KEYVAULT_URL
$AZ_APP_NAME        = if ($env:APP_NAME) { $env:APP_NAME } else { "planfinder-api" }
$AZ_IMAGE_NAME      = $AZ_APP_NAME
$AZ_LOCATION        = if ($env:AZURE_LOCATION) { $env:AZURE_LOCATION } else { "eastus" }
# Health URL is this app's own public endpoint (shown in README/STATUS.md
# already, not sensitive) — defaults to the production deploy, override via
# env if you're checking a different one.
$AZ_HEALTH_URL      = if ($env:HEALTH_URL) { $env:HEALTH_URL } else { "https://planfinder-api.icyfield-2a04cd4a.eastus.azurecontainerapps.io" }
$AZ_KEYVAULT_NAME   = if ($AZ_KEYVAULT_URL) { ([uri]$AZ_KEYVAULT_URL).Host.Split('.')[0] } else { $null }

$_missing = @()
foreach ($pair in @(
    @("AZURE_SUBSCRIPTION_ID", $AZ_SUBSCRIPTION_ID),
    @("AZURE_TENANT_ID", $AZ_TENANT_ID),
    @("RESOURCE_GROUP", $AZ_RESOURCE_GROUP),
    @("ACR_NAME", $AZ_ACR_NAME),
    @("ACR_SERVER", $AZ_ACR_SERVER),
    @("AZURE_KEYVAULT_URL", $AZ_KEYVAULT_URL)
)) {
    if (-not $pair[1]) { $_missing += $pair[0] }
}
if ($_missing.Count -gt 0) {
    Write-Host "  ✗ Missing env vars (see .env.example): $($_missing -join ', ')" -ForegroundColor Red
    exit 1
}

# ── Enforce correct subscription ──────────────────────────────────────────────
# Switch to the configured subscription on every script run, so a script
# doesn't silently run against whatever subscription `az login` left active.
$_current = az account show --query id -o tsv 2>$null
if ($_current -ne $AZ_SUBSCRIPTION_ID) {
    Write-Host "  ⚙ Switching subscription ($AZ_SUBSCRIPTION_ID)..." -ForegroundColor DarkGray
    az account set --subscription $AZ_SUBSCRIPTION_ID
    if ($LASTEXITCODE -ne 0) {
        Write-Host "  ✗ Failed to switch subscription. Run: az login --tenant $AZ_TENANT_ID" -ForegroundColor Red
        exit 1
    }
    Write-Host "  ✓ Subscription set to $AZ_SUBSCRIPTION_ID" -ForegroundColor DarkGray
} else {
    Write-Host "  ✓ Already on the correct subscription : $AZ_SUBSCRIPTION_ID" -ForegroundColor DarkGray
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
