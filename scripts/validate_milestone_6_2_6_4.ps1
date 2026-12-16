$ErrorActionPreference = 'Stop'
Write-Host '== Python compilation =='
python -m compileall -q backend frontend migrations tests
if ($LASTEXITCODE -ne 0) { throw 'Python compilation failed.' }
Write-Host '== Automated tests =='
python -m pytest -q tests/test_smoke.py tests/test_admin.py tests/test_milestone_62_64.py
if ($LASTEXITCODE -ne 0) { throw 'Automated tests failed.' }
Write-Host '== React production build =='
Push-Location frontend/react
try {
  npm install
  if ($LASTEXITCODE -ne 0) { throw 'npm install failed.' }
  npm run build
  if ($LASTEXITCODE -ne 0) { throw 'Vite production build failed.' }
} finally { Pop-Location }
Write-Host '== SQLite migration upgrade/downgrade/upgrade =='
$db = Join-Path $env:TEMP ("itinera-m64-" + [guid]::NewGuid().ToString('N') + '.db')
$env:DATABASE_URL = "sqlite:///$($db -replace '\\','/')"
try {
  alembic upgrade head
  if ($LASTEXITCODE -ne 0) { throw 'Alembic upgrade failed.' }
  alembic downgrade -1
  if ($LASTEXITCODE -ne 0) { throw 'Alembic downgrade failed.' }
  alembic upgrade head
  if ($LASTEXITCODE -ne 0) { throw 'Alembic re-upgrade failed.' }
} finally {
  Remove-Item Env:DATABASE_URL -ErrorAction SilentlyContinue
  Remove-Item $db -Force -ErrorAction SilentlyContinue
}
Write-Host 'Validation completed. Live Gemini, Duffel, Razorpay, PostgreSQL and browser/mobile E2E checks must be run separately with real sandbox credentials and services.'
