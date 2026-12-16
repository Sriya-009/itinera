param(
    [string]$BaseUrl = "https://localhost",
    [int]$TimeoutSeconds = 240,
    [switch]$SkipBuild
)
$ErrorActionPreference = "Stop"
if (-not (Test-Path ".env")) { throw "Missing .env. Copy .env.example to .env and configure secrets first." }
if (-not $SkipBuild) { docker compose build; if ($LASTEXITCODE -ne 0) { throw "Docker build failed." } }
docker compose up -d postgres redis
if ($LASTEXITCODE -ne 0) { throw "Could not start PostgreSQL/Redis." }
docker compose run --rm api alembic upgrade head
if ($LASTEXITCODE -ne 0) { throw "Database migration failed." }
docker compose up -d api streamlit worker beat
if ($LASTEXITCODE -ne 0) { throw "Could not start application services." }
docker compose --profile edge up -d nginx
if ($LASTEXITCODE -ne 0) { throw "Could not start Nginx. Confirm TLS certificates exist in deploy/nginx/certs/." }
$deadline = (Get-Date).AddSeconds($TimeoutSeconds)
$ready = $false
while ((Get-Date) -lt $deadline) {
    try {
        $r = Invoke-RestMethod -Uri "$BaseUrl/health/ready" -SkipCertificateCheck -TimeoutSec 5
        if ($r.status -eq "ready") { $ready = $true; break }
    } catch { Start-Sleep -Seconds 5 }
}
if (-not $ready) { docker compose ps; docker compose logs --tail 100 api worker beat; throw "Readiness did not become healthy within $TimeoutSeconds seconds." }
$webhook = Invoke-WebRequest -Uri "$BaseUrl/webhooks/razorpay" -Method Get -SkipCertificateCheck -SkipHttpErrorCheck -TimeoutSec 10
if ([int]$webhook.StatusCode -ne 405) { throw "Webhook route did not reach FastAPI (expected 405, got $($webhook.StatusCode))." }
$notifications = Invoke-WebRequest -Uri "$BaseUrl/notifications" -SkipCertificateCheck -SkipHttpErrorCheck -TimeoutSec 10
if ([int]$notifications.StatusCode -ne 401) { throw "Notifications route did not reach authenticated FastAPI endpoint (expected 401, got $($notifications.StatusCode))." }
$docs = Invoke-WebRequest -Uri "$BaseUrl/docs" -SkipCertificateCheck -TimeoutSec 10
if ($docs.Content -notmatch "swagger-ui") { throw "FastAPI /docs route was not served by FastAPI." }
$ui = Invoke-WebRequest -Uri "$BaseUrl/" -SkipCertificateCheck -TimeoutSec 10
if ($ui.StatusCode -ne 200) { throw "Streamlit root route failed." }
Write-Host "Staging HTTP route checks passed. Verify Streamlit WebSocket in a browser and inspect: docker compose logs -f worker beat nginx"
