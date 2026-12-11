# Seed login-able demo users with 12 months of coherent financial data.
# Usage:  powershell -ExecutionPolicy Bypass -File scripts\seed-demo.ps1 [-Users 1] [-Months 12] [-Seed 42] [-NoPrices]
# (Bypass is needed once if your system has script execution disabled; it only
#  applies to that one PowerShell process, it does not change system policy.
#  Make sure Docker Desktop is running first.)
#
# Demo holdings use real securities (AAPL, VOO, RELIANCE.BSE, AMFI schemes,
# BTC) with simulated quantities/cost bases. By default the job also fetches
# live provider quotes/FX and any supported history; pass -NoPrices for a
# deterministic offline seed whose holdings show as "unavailable" until the
# next refresh.
param(
    [int]$Users = 1,
    [int]$Months = 12,
    [int]$Seed = 42,
    [switch]$NoPrices
)
$ErrorActionPreference = "Stop"

# Backend entrypoint runs `alembic upgrade head` on start, so an existing
# pgdata volume is upgraded in place (this is what fixes
# "column users.is_demo does not exist" on old volumes).
docker compose up -d postgres objectstore backend
$priceArgs = if ($NoPrices) { '--no-prices' } else { '--prices' }
docker compose run --rm backend python -m app.jobs.seed_demo `
    --users $Users --months $Months --seed $Seed $priceArgs

Write-Host ""
Write-Host "Demo data seeded. Open http://localhost:5173 and log in with the"
Write-Host "credentials printed above (demo users only, safe to re-run = reset)."
