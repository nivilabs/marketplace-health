# tools/az_enable_service.ps1
#
# Reactivates the most recent revision of the planfinder-api Container App,
# undoing az_disable_service.ps1. min-replicas is 1 (always-on, set
# 2026-12-02), so reactivating brings a replica up immediately rather than
# waiting for the first request to trigger a cold start.
#
# Usage: .\tools\az_enable_service.ps1

. "$PSScriptRoot\az_config.ps1"

$revision = az containerapp revision list `
    --name $AZ_APP_NAME --resource-group $AZ_RESOURCE_GROUP --all `
    --query "sort_by(@, &properties.createdTime) | [-1].name" -o tsv

if ([string]::IsNullOrWhiteSpace($revision)) {
    Write-Host "✗ No revision found to activate." -ForegroundColor Red
    exit 1
}

Write-Host "► Activating revision $revision..." -ForegroundColor Cyan
az containerapp revision activate `
    --revision $revision `
    --resource-group $AZ_RESOURCE_GROUP

if ($LASTEXITCODE -eq 0) {
    Write-Host "✓ $AZ_APP_NAME is back online (may take a few seconds to respond — cold start)." -ForegroundColor Green
} else {
    Write-Host "✗ Failed to activate revision." -ForegroundColor Red
}
