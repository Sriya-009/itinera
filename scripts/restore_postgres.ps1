param([Parameter(Mandatory=$true)][string]$Backup, [string]$PassphraseFile = $env:BACKUP_PASSPHRASE_FILE)
$ErrorActionPreference = 'Stop'
if (-not (Test-Path $Backup)) { throw 'Backup file not found.' }
if (-not $PassphraseFile -or -not (Test-Path $PassphraseFile)) { throw 'Set BACKUP_PASSPHRASE_FILE to a protected passphrase file.' }
$confirm = Read-Host 'This replaces objects in the target itinera database. Type RESTORE to continue'
if ($confirm -ne 'RESTORE') { throw 'Restore cancelled.' }
$cmd = "gpg --batch --pinentry-mode loopback --quiet --decrypt --passphrase-file `"$PassphraseFile`" `"$Backup`" | docker compose exec -T postgres pg_restore -U itinera -d itinera --clean --if-exists --no-owner"
cmd.exe /c $cmd
if ($LASTEXITCODE -ne 0) { throw 'Restore failed.' }
