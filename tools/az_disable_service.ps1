# tools/az_disable_service.ps1
#
# Deactivates the current active revision of the planfinder-api Container App.
# Unlike normal scale-to-zero (min-replicas 0, which still wakes up on the
# next request), a deactivated revision serves nothing at all until
# reactivated — use this to take the backend fully offline on purpose.
#
# Usage: .\tools\az_disable_service.ps1

. "$PSScriptRoot\az_config.ps1"

$revision = az containerapp revision list `
    --name $AZ_APP_NAME --resource-group $AZ_RESOURCE_GROUP `
    --query "[?properties.active] | [0].name" -o tsv

if ([string]::IsNullOrWhiteSpace($revision)) {
    Write-Host "⚠ No active revision found — nothing to disable." -ForegroundColor Yellow
    exit 0
}

Write-Host "► Deactivating revision $revision..." -ForegroundColor Cyan
az containerapp revision deactivate `
    --revision $revision `
    --resource-group $AZ_RESOURCE_GROUP

if ($LASTEXITCODE -eq 0) {
    Write-Host "✓ $AZ_APP_NAME is now offline." -ForegroundColor Green
    Write-Host "  Bring it back: .\tools\az_enable_service.ps1" -ForegroundColor DarkGray
} else {
    Write-Host "✗ Failed to deactivate revision." -ForegroundColor Red
}
