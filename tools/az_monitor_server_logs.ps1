# tools/az_monitor_server_logs.ps1
#
# Live-tails planfinder-api's Container App logs. Auto-reconnects on
# timeout/disconnect; Ctrl+C exits cleanly.
#
# Usage: .\tools\az_monitor_server_logs.ps1

. "$PSScriptRoot\az_config.ps1"
$containerAppName = $AZ_APP_NAME
$resourceGroup    = $AZ_RESOURCE_GROUP
$tailLines        = 50
$reconnectDelay   = 3

Write-Host "--- Log Stream: $containerAppName ---" -ForegroundColor Cyan
Write-Host "Press Ctrl+C to stop." -ForegroundColor Yellow
Write-Host ""

az account show --output none 2>$null
if ($LASTEXITCODE -ne 0) {
    Write-Error "Not logged into Azure CLI. Run 'az login' first."
    exit 1
}

Write-Host "Checking for active replicas..." -ForegroundColor Gray
$replicas = az containerapp replica list `
    --name $containerAppName `
    --resource-group $resourceGroup | ConvertFrom-Json

if ($null -eq $replicas -or $replicas.Count -eq 0) {
    Write-Warning "No active replicas found. The app may be scaled to zero."
    Write-Host "Hint: Visit the App URL to wake it up, then re-run this script." -ForegroundColor Yellow
}

$attempt = 0
while ($true) {
    $attempt++
    if ($attempt -gt 1) {
        Write-Host ""
        Write-Host "[$(Get-Date -Format 'HH:mm:ss')] Stream ended (timeout or disconnect). Reconnecting in ${reconnectDelay}s..." -ForegroundColor DarkYellow
        Start-Sleep -Seconds $reconnectDelay
        Write-Host "[$(Get-Date -Format 'HH:mm:ss')] Reconnecting (attempt $attempt)..." -ForegroundColor Cyan
        Write-Host ""
    }

    try {
        az containerapp logs show `
            --name $containerAppName `
            --resource-group $resourceGroup `
            --tail $tailLines `
            --follow `
            --format text
    }
    catch [System.Management.Automation.PipelineStoppedException] {
        Write-Host ""
        Write-Host "Log stream stopped." -ForegroundColor Cyan
        exit 0
    }
    catch {
        Write-Host ""
        Write-Warning "Unexpected error: $_"
        Write-Host "Retrying in ${reconnectDelay}s..." -ForegroundColor DarkYellow
        Start-Sleep -Seconds $reconnectDelay
    }
}
