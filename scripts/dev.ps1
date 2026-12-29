param(
  [Parameter(Mandatory = $true)]
  [ValidateSet("up", "down", "ps", "logs", "test", "smoke", "deploy", "rollback", "config")]
  [string]$Command,
  [string]$Tag = ""
)

$ErrorActionPreference = "Stop"
switch ($Command) {
  "up" {
    if (-not (Test-Path ".env")) { Copy-Item ".env.example" ".env" }
    & "$PSScriptRoot\deploy.ps1" -Tag $Tag
  }
  "down" { docker compose -f infra/docker-compose.yml --env-file .env down }
  "ps" { docker compose -f infra/docker-compose.yml --env-file .env ps }
  "logs" { docker compose -f infra/docker-compose.yml --env-file .env logs -f --tail=100 }
  "config" { docker compose -f infra/docker-compose.yml --env-file .env.example config }
  "smoke" { & "$PSScriptRoot\smoke.ps1" }
  "deploy" { & "$PSScriptRoot\deploy.ps1" -Tag $Tag }
  "rollback" { & "$PSScriptRoot\rollback.ps1" }
  "test" {
    Push-Location api; .\.venv\Scripts\pytest.exe -v; Pop-Location
    Push-Location web; pnpm run typecheck; pnpm run build; pnpm run scan:bundle; Pop-Location
  }
}
