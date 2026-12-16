$ErrorActionPreference = 'Stop'
Set-Location (Join-Path $PSScriptRoot 'frontend/react')
if (-not (Test-Path 'node_modules')) { npm install }
npm run dev
