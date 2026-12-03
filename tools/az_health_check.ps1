# tools/az_health_check.ps1
#
# Checks the planfinder-api backend: HTTP /health, /version, and the active
# Container App revision/image. min-replicas is 1 (set 2026-12-02 after
# cold-start delays during testing were mistaken for the backend being
# down) — one replica is always running, so "Running" is the expected
# state. "ScaledToZero" would mean min-replicas got reset; investigate.
#
# Usage: .\tools\az_health_check.ps1

. "$PSScriptRoot\az_config.ps1"
$APP_NAME       = $AZ_APP_NAME
$RESOURCE_GROUP = $AZ_RESOURCE_GROUP
$BASE_URL       = $AZ_HEALTH_URL

Write-Host "`n► Checking backend health..." -ForegroundColor Cyan

# ── HTTP /health ───────────────────────────────────────────────────────────────
try {
    $health = Invoke-RestMethod "$BASE_URL/health" -TimeoutSec 60
    if ($health.status -eq "healthy") {
        Write-Host "✓ Backend is healthy" -ForegroundColor Green
    } else {
        Write-Host "⚠ Unexpected /health response: $($health | ConvertTo-Json -Compress)" -ForegroundColor Yellow
    }
} catch {
    Write-Host "✗ /health call failed — with min-replicas 1 this usually means the backend is actually down, not cold-starting." -ForegroundColor Red
    Write-Host "  Error: $($_.Exception.Message)" -ForegroundColor Red
    Write-Host "  Check logs: .\tools\az_monitor_server_logs.ps1" -ForegroundColor DarkGray
}

# ── HTTP /version ────────────────────────────────────────────────────────────
try {
    $version = Invoke-RestMethod "$BASE_URL/version" -TimeoutSec 30
    Write-Host "  Version     : $($version.version)"
    Write-Host "  Build date  : $($version.build_date)"
} catch {
    Write-Host "⚠ Could not fetch /version: $($_.Exception.Message)" -ForegroundColor Yellow
}

# ── Active revision + image tag ───────────────────────────────────────────────
Write-Host ""
Write-Host "► Checking active revision..." -ForegroundColor Cyan
try {
    $revisions = az containerapp revision list `
        --name $APP_NAME `
        --resource-group $RESOURCE_GROUP `
        --query "[?properties.active].{revision:name, state:properties.runningState, health:properties.healthState, image:properties.template.containers[0].image}" `
        --output json 2>$null | ConvertFrom-Json

    if ($revisions) {
        foreach ($r in $revisions) {
            $tag    = ($r.image -split ":")[-1]
            $isGood = $r.state -eq "Running"
            $mark   = if ($isGood) { "✓" } else { "⚠" }
            $color  = if ($isGood) { "Green" } else { "Yellow" }
            Write-Host "$mark Active revision : $($r.revision)" -ForegroundColor $color
            Write-Host "  Running state   : $($r.state)$(if ($r.state -eq 'ScaledToZero') { '  (unexpected with min-replicas 1 — check for config drift)' })"
            Write-Host "  Health state    : $($r.health)"
            Write-Host "  Image tag       : $tag"
        }
    } else {
        Write-Host "⚠ No active revision found — service may be disabled. Run .\tools\az_enable_service.ps1" -ForegroundColor Yellow
    }
} catch {
    Write-Host "⚠ Could not fetch revision info: $($_.Exception.Message)" -ForegroundColor Yellow
}

Write-Host ""
