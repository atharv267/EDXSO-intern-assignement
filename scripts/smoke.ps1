param(
  [string]$BaseUrl = "http://127.0.0.1:8080",
  [int]$MaxWaitSeconds = 60
)

$ErrorActionPreference = "Stop"
Write-Host "Running smoke tests against $BaseUrl"

$deadline = (Get-Date).AddSeconds($MaxWaitSeconds)
$liveOk = $false
while ((Get-Date) -lt $deadline) {
  try {
    $res = Invoke-WebRequest -Uri "$BaseUrl/api/health/live" -UseBasicParsing -TimeoutSec 5
    if ($res.StatusCode -eq 200) { $liveOk = $true; break }
  } catch { }
  Start-Sleep -Seconds 2
}
if (-not $liveOk) { throw "FAIL: /api/health/live did not become ready within ${MaxWaitSeconds}s" }
Write-Host "PASS: GET /api/health/live"

$ready = (Invoke-WebRequest -Uri "$BaseUrl/api/health/ready" -UseBasicParsing -TimeoutSec 5).Content
if ($ready -notmatch '"db"\s*:\s*"up"') { throw "FAIL: /api/health/ready did not report db=up: $ready" }
Write-Host "PASS: GET /api/health/ready (db=up)"

$studio = (Invoke-WebRequest -Uri "$BaseUrl/" -UseBasicParsing -TimeoutSec 10).Content
if ($studio -notmatch "Generate Video Ad") { throw "FAIL: / did not render Studio heading" }
Write-Host "PASS: GET / renders Studio UI"

$login = (Invoke-WebRequest -Uri "$BaseUrl/login" -UseBasicParsing -TimeoutSec 10).Content
if ($login -notmatch "Sign in") { throw "FAIL: /login did not render Sign in heading" }
Write-Host "PASS: GET /login renders auth page"

$catalog = (Invoke-WebRequest -Uri "$BaseUrl/api/demo/catalog" -UseBasicParsing -TimeoutSec 10).Content
if ($catalog -notmatch "fictional-solar-lamp") { throw "FAIL: /api/demo/catalog missing seed item" }
Write-Host "PASS: GET /api/demo/catalog returns seeded fictional records"

try {
  $m = Invoke-WebRequest -Uri "$BaseUrl/metrics" -UseBasicParsing -TimeoutSec 5
  throw "FAIL: expected /metrics to return 403, got $($m.StatusCode)"
} catch {
  if ($_.Exception.Response.StatusCode.value__ -ne 403) { throw }
}
Write-Host "PASS: GET /metrics blocked at proxy (403)"

$hdrResp = Invoke-WebRequest -Uri "$BaseUrl/api/health/live" -UseBasicParsing -TimeoutSec 5
if ($hdrResp.Headers["X-Content-Type-Options"] -ne "nosniff") { throw "FAIL: missing X-Content-Type-Options" }
if ($hdrResp.Headers["X-Frame-Options"] -ne "DENY") { throw "FAIL: missing X-Frame-Options" }
Write-Host "PASS: security headers present"

Write-Host "ALL SMOKE TESTS PASSED"
