$ErrorActionPreference = "Stop"
$HistoryFile = ".deploy_history"

if (-not (Test-Path $HistoryFile)) {
  throw "ERROR: No deployment history found ($HistoryFile)."
}

$Lines = @(Get-Content $HistoryFile | Where-Object { $_.Trim() -ne "" })
if ($Lines.Count -lt 2) {
  throw "ERROR: Need at least two deployed tags in $HistoryFile to roll back."
}

$CurrentTag = $Lines[-1]
$TargetTag = $Lines[-2]

Write-Host "Rolling back from IMAGE_TAG=$CurrentTag -> IMAGE_TAG=$TargetTag"
$env:IMAGE_TAG = $TargetTag
docker compose -f infra/docker-compose.yml --env-file .env up -d
if ($LASTEXITCODE -ne 0) { throw "docker compose up failed during rollback" }

& "$PSScriptRoot\smoke.ps1"
Add-Content -Path $HistoryFile -Value $TargetTag
Write-Host "ROLLBACK SUCCEEDED: active IMAGE_TAG=$TargetTag"
