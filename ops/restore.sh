#!/usr/bin/env bash
# Restore a backup into an EMPTY database/schema (never over production data). Usage: DATABASE_URL=... ops/restore.sh file.dump
set -euo pipefail
: "${DATABASE_URL:?}"; F="${1:?backup file}"
[ -f "$F.sha256" ] && sha256sum -c "$F.sha256"
pg_restore --no-owner --no-privileges --exit-on-error --dbname="$DATABASE_URL" "$F"
echo "restored. now run ops/verify_restore.sql and re-grant the app role (python manage.py migrate does not re-run grants):"
echo "  GRANT USAGE ON SCHEMA <schema> TO moalemy_app; GRANT SELECT,INSERT,UPDATE,DELETE ON ALL TABLES IN SCHEMA <schema> TO moalemy_app;"
