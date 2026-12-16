#!/usr/bin/env bash
set -euo pipefail
: "${BACKUP_PASSPHRASE_FILE:?Set BACKUP_PASSPHRASE_FILE to a protected file containing the backup passphrase}"
[[ "$#" -eq 2 ]] || { echo "Usage: $0 documents.tar.gz.gpg indexes.tar.gz.gpg" >&2; exit 2; }
[[ -f "$1" && -f "$2" ]] || { echo 'Both encrypted archives must exist.' >&2; exit 2; }
command -v gpg >/dev/null || { echo 'gpg is required' >&2; exit 2; }
command -v docker >/dev/null || { echo 'docker is required' >&2; exit 2; }
printf 'This replaces both persistent travel-data volumes. Type RESTORE to continue: '
read -r ANSWER
[[ "$ANSWER" == RESTORE ]] || { echo 'Cancelled'; exit 1; }
restore_volume() {
  local volume="$1" encrypted="$2" plain
  plain="$(mktemp)"
  rm -f "$plain"
  trap 'rm -f "$plain"' RETURN
  gpg --batch --pinentry-mode loopback --quiet --decrypt --passphrase-file "$BACKUP_PASSPHRASE_FILE" --output "$plain" "$encrypted"
  docker run --rm -v "$volume:/target" -v "$plain:/backup.tar.gz:ro" alpine:3.20 sh -c 'find /target -mindepth 1 -maxdepth 1 -exec rm -rf {} + && tar xzf /backup.tar.gz -C /target'
  rm -f "$plain"
  trap - RETURN
}
restore_volume itinera_user_documents "$1"
restore_volume itinera_user_indexes "$2"
echo 'Encrypted travel documents and FAISS indexes restored.'
