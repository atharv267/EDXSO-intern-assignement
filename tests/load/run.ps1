param(
  [ValidateSet("baseline", "tuned")]
  [string]$Label = "baseline",
  [string]$BaseUrl = "http://host.docker.internal:8080",
  [string]$Duration = "60s",
  [string]$TestTokens = ""
)

$ErrorActionPreference = "Stop"
$OutDir = Join-Path $PSScriptRoot "results"
New-Item -ItemType Directory -Force -Path $OutDir | Out-Null

Write-Host "Running k6 load test ($Label) against LOCAL ORIGIN $BaseUrl (NOT through Cloudflare)"
docker run --rm -i `
  -e "BASE_URL=$BaseUrl" `
  -e "LOAD_DURATION=$Duration" `
  -e "TEST_TOKENS=$TestTokens" `
  -v "${PSScriptRoot}:/scripts:ro" `
  -v "${OutDir}:/results" `
  grafana/k6:2.4.0 run `
  --summary-export="/results/$Label.json" `
  /scripts/generate.js

Write-Host "Saved summary to $OutDir\$Label.json"
