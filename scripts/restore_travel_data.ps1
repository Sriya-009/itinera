param(
  [Parameter(Mandatory=$true)][string]$DocumentsArchive,
  [Parameter(Mandatory=$true)][string]$IndexesArchive,
  [string]$PassphraseFile = $env:BACKUP_PASSPHRASE_FILE
)
$ErrorActionPreference = 'Stop'
if (!(Test-Path $DocumentsArchive) -or !(Test-Path $IndexesArchive)) { throw 'Both encrypted archives must exist.' }
if (-not $PassphraseFile -or -not (Test-Path $PassphraseFile)) { throw 'Set BACKUP_PASSPHRASE_FILE to a protected passphrase file.' }
if (-not (Get-Command gpg -ErrorAction SilentlyContinue)) { throw 'Install GnuPG and ensure gpg is on PATH.' }
Write-Warning 'Restore replaces the contents of both Itinera document/index volumes.'
$confirm = Read-Host 'Type RESTORE to continue'
if ($confirm -ne 'RESTORE') { throw 'Restore cancelled.' }
foreach ($item in @(@('itinera_user_documents',(Resolve-Path $DocumentsArchive).Path),@('itinera_user_indexes',(Resolve-Path $IndexesArchive).Path))) {
  $volume = $item[0]; $encrypted = $item[1]
  $tmp = Join-Path $env:TEMP "$volume-restore-$([guid]::NewGuid().ToString('N')).tar.gz"
  try {
    gpg --batch --pinentry-mode loopback --quiet --decrypt --passphrase-file $PassphraseFile --output $tmp $encrypted
    if ($LASTEXITCODE -ne 0) { throw "Decryption failed for $volume" }
    docker run --rm -v "${volume}:/target" -v "${tmp}:/backup.tar.gz:ro" alpine:3.20 sh -c 'find /target -mindepth 1 -maxdepth 1 -exec rm -rf {} + && tar xzf /backup.tar.gz -C /target'
    if ($LASTEXITCODE -ne 0) { throw "Restore failed for $volume" }
  } finally { Remove-Item $tmp -Force -ErrorAction SilentlyContinue }
}
Write-Host 'Encrypted travel documents and FAISS indexes restored.'
