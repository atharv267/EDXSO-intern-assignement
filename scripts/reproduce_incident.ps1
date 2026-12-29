param(
  [ValidateSet("start", "stop")]
  [string]$Action = "start"
)

$ErrorActionPreference = "Stop"

if ($Action -eq "start") {
  Write-Host "Starting SAFE local incident simulation (injecting http://localhost:8000/api call via proxy overlay)..."
  docker compose -f infra/docker-compose.yml -f infra/docker-compose.observability.yml -f infra/docker-compose.incident.yml --env-file .env up -d proxy
  Write-Host "Incident injected. Within 2-4 minutes verify:"
  Write-Host "  - Prometheus Alerts: http://127.0.0.1:9090/alerts  (expect SyntheticGenerateFailed firing)"
  Write-Host "  - Alertmanager:      http://127.0.0.1:9093"
  Write-Host "  - Grafana Dashboard: http://127.0.0.1:3001"
  Write-Host "Restore normal proxy with: .\scripts\reproduce_incident.ps1 -Action stop"
} else {
  Write-Host "Restoring clean same-origin proxy..."
  docker compose -f infra/docker-compose.yml -f infra/docker-compose.observability.yml --env-file .env up -d proxy
  & "$PSScriptRoot\smoke.ps1"
  Write-Host "Incident simulation stopped; canary should recover on next 60s run."
}
