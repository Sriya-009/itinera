#!/usr/bin/env bash
set -euo pipefail
: "${BACKUP_PASSPHRASE_FILE:?Set BACKUP_PASSPHRASE_FILE to a protected file containing the backup passphrase}"
command -v gpg >/dev/null || { echo 'gpg is required' >&2; exit 2; }
command -v docker >/dev/null || { echo 'docker is required' >&2; exit 2; }
mkdir -p "${1:-./backups}"
OUT_DIR="$(cd "${1:-./backups}" && pwd)"
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
for VOLUME in itinera_user_documents itinera_user_indexes; do
  TMP_ARCHIVE="$(mktemp)"
  trap 'rm -f "$TMP_ARCHIVE"' EXIT
  docker run --rm -v "$VOLUME:/source:ro" alpine:3.20 sh -c 'cd /source && tar czf - .' > "$TMP_ARCHIVE"
  OUT="$OUT_DIR/${VOLUME}-${STAMP}.tar.gz.gpg"
  gpg --batch --yes --pinentry-mode loopback --symmetric --cipher-algo AES256 --passphrase-file "$BACKUP_PASSPHRASE_FILE" --output "$OUT" "$TMP_ARCHIVE"
  chmod 600 "$OUT"
  rm -f "$TMP_ARCHIVE"
  trap - EXIT
done
echo "Encrypted travel document and FAISS volume backups saved in $OUT_DIR"
