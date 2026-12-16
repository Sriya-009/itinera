param([string]$OutputDir = "./backups", [string]$PassphraseFile = $env:BACKUP_PASSPHRASE_FILE)
$ErrorActionPreference = 'Stop'
if (-not $PassphraseFile -or -not (Test-Path $PassphraseFile)) { throw 'Set BACKUP_PASSPHRASE_FILE to a protected passphrase file.' }
if (-not (Get-Command gpg -ErrorAction SilentlyContinue)) { throw 'Install GnuPG and ensure gpg is on PATH.' }
New-Item -ItemType Directory -Force -Path $OutputDir | Out-Null
$resolvedOut = (Resolve-Path $OutputDir).Path
$stamp = (Get-Date).ToUniversalTime().ToString('yyyyMMddTHHmmssZ')
foreach ($volume in @('itinera_user_documents','itinera_user_indexes')) {
  $tmp = Join-Path $resolvedOut "$volume-$stamp.tar.gz"
  $out = Join-Path $resolvedOut "$volume-$stamp.tar.gz.gpg"
  try {
    docker run --rm -v "${volume}:/source:ro" -v "${resolvedOut}:/backup" alpine:3.20 sh -c "cd /source && tar czf /backup/$volume-$stamp.tar.gz ."
    if ($LASTEXITCODE -ne 0) { throw "Archive creation failed for $volume" }
    gpg --batch --yes --pinentry-mode loopback --symmetric --cipher-algo AES256 --passphrase-file $PassphraseFile --output $out $tmp
    if ($LASTEXITCODE -ne 0) { throw "Encryption failed for $volume" }
  } finally { Remove-Item $tmp -Force -ErrorAction SilentlyContinue }
}
Write-Host "Encrypted travel document and FAISS volume backups saved in $resolvedOut"
