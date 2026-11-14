# Unified quality check runner for Waypoint (ruff + mypy + pytest)
$ErrorActionPreference = "Stop"

Write-Host "==> Running ruff check..." -ForegroundColor Cyan
python -m ruff check .
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host "==> Running mypy check..." -ForegroundColor Cyan
python -m mypy waypoint
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host "==> Running pytest suite with coverage..." -ForegroundColor Cyan
python -m pytest -q --cov=waypoint --cov-report=term --cov-fail-under=95
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host "==> All quality checks passed!" -ForegroundColor Green
