#!/usr/bin/env bash
set -euo pipefail
: "${BACKUP_PASSPHRASE_FILE:?Set BACKUP_PASSPHRASE_FILE to the protected backup passphrase file}"
: "${1:?Usage: scripts/restore_postgres.sh backups/itinera-<timestamp>.dump.gpg}"
command -v gpg >/dev/null || { echo 'gpg is required' >&2; exit 2; }
echo 'WARNING: This replaces objects in the target itinera database.'
read -r -p 'Type RESTORE to continue: ' confirm
[[ "$confirm" == RESTORE ]] || exit 1
gpg --batch --pinentry-mode loopback --quiet --decrypt --passphrase-file "$BACKUP_PASSPHRASE_FILE" "$1" | docker compose exec -T postgres pg_restore -U itinera -d itinera --clean --if-exists --no-owner
