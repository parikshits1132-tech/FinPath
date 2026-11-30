# Verify the Docker Compose memory profiles stay within their host budgets.
# Core (default) targets ~650-950 MB inside a 4 GB host budget; the Full Stack
# (pipeline + monitoring) targets ~2.0-2.8 GB inside a 6 GB host budget.
param(
    [ValidateSet("core", "full", "both")]
    [string]$Profile = "both"
)

$ErrorActionPreference = "Stop"

function Show-Memory([string]$Label) {
    Write-Host "`n$Label"
    $stats = docker stats --no-stream --format "{{.Name}}|{{.MemUsage}}|{{.MemPerc}}" |
        Where-Object { $_ -match "^finpath-" }
    if (-not $stats) {
        Write-Host "  (no finpath containers running)"
        return
    }
    $stats | ForEach-Object {
        $name, $usage, $percent = $_ -split "\|"
        Write-Host ("  {0,-28} {1,-22} {2}" -f $name, $usage, $percent)
    }
}

if ($Profile -in @("core", "both")) {
    Write-Host "Starting core stack (4 GB host budget)..."
    docker compose up -d
    Start-Sleep -Seconds 5
    Show-Memory "Core profile (target ~650-950 MB):"
}

if ($Profile -in @("full", "both")) {
    Write-Host "`nStarting full stack (pipeline + monitoring, 6 GB host budget)..."
    docker compose --profile pipeline --profile monitoring up -d
    Start-Sleep -Seconds 15
    Show-Memory "Full stack (target ~2.0-2.8 GB):"
}

Write-Host "`nDeclared per-service memory limits (docker compose config):"
docker compose --profile pipeline --profile monitoring config |
    Select-String -Pattern "memory:" |
    ForEach-Object { "  " + $_.Line.Trim() }
