#!/usr/bin/env bash
# Local deploy + backup/restore rehearsal on a throwaway PostgreSQL. Proves: private-schema install, app runs as the
# restricted login role, RLS holds, backup -> restore into an empty DB gives identical data.
# Usage: PGHOST=<socket dir or host> PGUSER=postgres PG_DUMP=/path/to/pg_dump PG_RESTORE=/path/to/pg_restore ops/rehearsal.sh
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"; cd "$ROOT/apps/api"
export DB_HOST="${PGHOST}" DB_SCHEMA=moalemy PGUSER="${PGUSER:-postgres}"
PGD="${PG_DUMP:-pg_dump}"; PGR="${PG_RESTORE:-pg_restore}"
psql -d postgres -qc "DROP DATABASE IF EXISTS moalemy_rehearsal" -c "DROP DATABASE IF EXISTS moalemy_restored" -c "CREATE DATABASE moalemy_rehearsal"
psql -d moalemy_rehearsal -qc "CREATE SCHEMA moalemy"
psql -d postgres -qc "DO \$\$ BEGIN IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='moalemy_login') THEN CREATE ROLE moalemy_login LOGIN NOSUPERUSER NOBYPASSRLS IN ROLE moalemy_app; END IF; END \$\$" 2>/dev/null || {
  psql -d postgres -qc "CREATE ROLE moalemy_app NOLOGIN" ; psql -d postgres -qc "CREATE ROLE moalemy_login LOGIN NOSUPERUSER NOBYPASSRLS IN ROLE moalemy_app"; }
echo "== migrate as owner into private schema 'moalemy'"
DB_NAME=moalemy_rehearsal DB_USER=$PGUSER python3 manage.py migrate --noinput | tail -2
psql -d moalemy_rehearsal -Atc "select nspname from pg_namespace where nspname in ('public','moalemy') order by 1; select count(*) from information_schema.tables where table_schema='moalemy'; select count(*) from information_schema.tables where table_schema='public'"
echo "== run the app as restricted login role: seed + request"
DB_NAME=moalemy_rehearsal DB_USER=moalemy_login RLS_APP_ROLE=moalemy_app python3 - <<'PY'
import os, django; os.environ["DJANGO_SETTINGS_MODULE"] = "config.settings"; django.setup()
from django.db import connection
from apps.accounts import services as svc
u, t = svc.register_teacher("معلم تجريبي", "01099999999", "Str0ng-Pass!")
with connection.cursor() as c:
    c.execute("SELECT rolsuper, rolbypassrls, current_user FROM pg_roles WHERE rolname=current_user"); print("runtime role:", c.fetchone())
from django.test import Client
cl = Client(); r = cl.get("/api/v1/auth/csrf"); tok = r.json()["data"]["csrf"]
r = cl.post("/api/v1/auth/login", '{"phone":"01099999999","password":"Str0ng-Pass!"}', content_type="application/json", HTTP_X_CSRF_TOKEN=tok); print("login:", r.status_code)
print("students:", cl.get("/api/v1/students").status_code)
PY
echo "== backup"
mkdir -p /tmp/rehearsal_bk; F=/tmp/rehearsal_bk/r.dump
"$PGD" --format=custom --no-owner --no-privileges --schema=moalemy -d moalemy_rehearsal -f $F; sha256sum $F > $F.sha256; sha256sum -c $F.sha256
echo "== restore into an empty database"
psql -d postgres -qc "CREATE DATABASE moalemy_restored"
"$PGR" --no-owner --no-privileges --exit-on-error -d moalemy_restored $F
for T in users tenants tenant_memberships audit_logs; do
  A=$(psql -d moalemy_rehearsal -Atc "select count(*) from moalemy.$T"); B=$(psql -d moalemy_restored -Atc "select count(*) from moalemy.$T"); echo "$T: original=$A restored=$B"; [ "$A" = "$B" ] || { echo MISMATCH; exit 1; }
done
psql -d moalemy_restored -qc "SET search_path=moalemy" -f "$ROOT/ops/verify_restore.sql"
echo REHEARSAL_OK
