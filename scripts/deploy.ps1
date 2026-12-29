param(
  [string]$Tag = ""
)

$ErrorActionPreference = "Stop"
if (-not $Tag) {
  $Tag = (git rev-parse --short HEAD 2>$null)
  if (-not $Tag) { $Tag = "0.1.0" }
}
if (-not (Test-Path ".env")) {
  throw "ERROR: .env is missing. Copy .env.example to .env and fill placeholders."
}

$HistoryFile = ".deploy_history"
$PrevTag = ""
if (Test-Path $HistoryFile) {
  $PrevTag = (Get-Content $HistoryFile -Tail 1)
}

Write-Host "Deploying IMAGE_TAG=$Tag (previous=$(if ($PrevTag) { $PrevTag } else { 'none' }))"
$env:IMAGE_TAG = $Tag
docker compose -f infra/docker-compose.yml --env-file .env build api web
if ($LASTEXITCODE -ne 0) { throw "docker compose build failed" }
docker compose -f infra/docker-compose.yml --env-file .env up -d
if ($LASTEXITCODE -ne 0) { throw "docker compose up failed" }

try {
  & "$PSScriptRoot\smoke.ps1"
  Add-Content -Path $HistoryFile -Value $Tag
  Write-Host "DEPLOY SUCCEEDED: IMAGE_TAG=$Tag"
} catch {
  Write-Host "ERROR: Smoke tests failed for IMAGE_TAG=$Tag"
  if ($PrevTag) {
    Write-Host "Attempting automatic rollback to IMAGE_TAG=$PrevTag"
    $env:IMAGE_TAG = $PrevTag
    docker compose -f infra/docker-compose.yml --env-file .env up -d
    & "$PSScriptRoot\smoke.ps1"
  }
  throw
}
