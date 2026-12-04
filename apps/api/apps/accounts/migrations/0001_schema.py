"""Creates the full reference schema (docs: schema.sql at repo root) so constraints, composite tenant FKs,
append-only triggers and RLS exist exactly as designed. Models are managed=False and map onto these tables.
Later phases add numbered migrations (0002...) as SQL or ORM changes; schema.sql is the baseline snapshot."""
import os
from pathlib import Path
from django.db import migrations

SCHEMA_NAME = os.environ.get("DB_SCHEMA", "public")      # prod: a private schema (e.g. moalemy), never exposed by a Data/REST API
SCHEMA = Path(__file__).resolve().parents[5] / "schema.sql"

APP_ROLE = """
DO $$ BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'moalemy_app') THEN CREATE ROLE moalemy_app NOLOGIN; END IF;
END $$;
GRANT USAGE ON SCHEMA __SCHEMA__ TO moalemy_app;
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA __SCHEMA__ TO moalemy_app;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA __SCHEMA__ TO moalemy_app;
REVOKE UPDATE, DELETE ON audit_logs, payment_transactions, payment_allocations, receipts, financial_adjustments, exam_result_history, attendance_corrections FROM moalemy_app;
GRANT EXECUTE ON FUNCTION platform_counts(), tenant_counts() TO moalemy_app;
"""
class Migration(migrations.Migration):
    initial = True
    dependencies = []
    operations = [migrations.RunSQL(SCHEMA.read_text().replace('__SCHEMA__', SCHEMA_NAME), reverse_sql=migrations.RunSQL.noop), migrations.RunSQL(APP_ROLE.replace('__SCHEMA__', SCHEMA_NAME), reverse_sql=migrations.RunSQL.noop)]
