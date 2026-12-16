#!/usr/bin/env bash
set -euo pipefail
: "${BACKUP_PASSPHRASE_FILE:?Set BACKUP_PASSPHRASE_FILE to a protected file containing the backup passphrase}"
command -v gpg >/dev/null || { echo 'gpg is required' >&2; exit 2; }
command -v docker >/dev/null || { echo 'docker is required' >&2; exit 2; }
mkdir -p backups
stamp="$(date -u +%Y%m%dT%H%M%SZ)"
out="backups/itinera-${stamp}.dump.gpg"
tmp="$(mktemp)"
trap 'rm -f "$tmp"' EXIT
docker compose exec -T postgres pg_dump -U itinera -d itinera -Fc --no-owner > "$tmp"
gpg --batch --yes --pinentry-mode loopback --symmetric --cipher-algo AES256 --passphrase-file "$BACKUP_PASSPHRASE_FILE" --output "$out" "$tmp"
chmod 600 "$out"
echo "Encrypted backup created: $out"
