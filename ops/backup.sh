#!/usr/bin/env bash
# Logical backup of the Moalemy schema. Usage: DATABASE_URL=postgres://... ops/backup.sh [outdir]
# Needs pg_dump with major version >= the server's. Output is encrypted if BACKUP_GPG_RECIPIENT is set.
set -euo pipefail
: "${DATABASE_URL:?set DATABASE_URL (use the owner/migration role, never print it)}"
SCHEMA="${DB_SCHEMA:-public}"; OUT="${1:-./backups}"; mkdir -p "$OUT"
F="$OUT/moalemy-$(date -u +%Y%m%dT%H%M%SZ).dump"
pg_dump --format=custom --no-owner --no-privileges --schema="$SCHEMA" "$DATABASE_URL" -f "$F"
if [ -n "${BACKUP_GPG_RECIPIENT:-}" ]; then gpg --yes -e -r "$BACKUP_GPG_RECIPIENT" -o "$F.gpg" "$F" && shred -u "$F" && F="$F.gpg"; fi
sha256sum "$F" > "$F.sha256"; echo "backup written: $F"
# keep the newest 14 files
ls -1t "$OUT"/moalemy-*.dump* 2>/dev/null | grep -v sha256 | tail -n +15 | xargs -r rm -f
