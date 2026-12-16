param([string]$PassphraseFile = $env:BACKUP_PASSPHRASE_FILE)
$ErrorActionPreference = 'Stop'
if (-not $PassphraseFile -or -not (Test-Path $PassphraseFile)) { throw 'Set BACKUP_PASSPHRASE_FILE to a protected passphrase file.' }
if (-not (Get-Command gpg -ErrorAction SilentlyContinue)) { throw 'Install GnuPG and ensure gpg is on PATH.' }
New-Item -ItemType Directory -Force -Path backups | Out-Null
$stamp = (Get-Date).ToUniversalTime().ToString('yyyyMMddTHHmmssZ')
$tmp = Join-Path $env:TEMP "itinera-$stamp.dump"
$out = "backups/itinera-$stamp.dump.gpg"
try {
  $cmd = "docker compose exec -T postgres pg_dump -U itinera -d itinera -Fc --no-owner > `"$tmp`""
  cmd.exe /c $cmd
  if ($LASTEXITCODE -ne 0) { throw 'pg_dump failed.' }
  gpg --batch --yes --pinentry-mode loopback --symmetric --cipher-algo AES256 --passphrase-file $PassphraseFile --output $out $tmp
  if ($LASTEXITCODE -ne 0) { throw 'GPG encryption failed.' }
  Write-Host "Encrypted backup created: $out"
} finally { Remove-Item $tmp -Force -ErrorAction SilentlyContinue }
