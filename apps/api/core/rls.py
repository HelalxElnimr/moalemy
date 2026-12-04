"""Row level security helpers. The request already runs as the restricted role (see core/auth.py).
tenant_scope() is the ONLY way code reads another tenant's rows: after the caller has verified, in code,
that the actor may (a parent with a verified link to the student, or an admin holding a live support grant)."""
from contextlib import contextmanager
from django.db import connection

def _set(tenant_id):
    with connection.cursor() as c: c.execute("SELECT set_config('app.tenant_id', %s, true)", [str(tenant_id or "")])
@contextmanager
def tenant_scope(tenant_id):
    with connection.cursor() as c: c.execute("SELECT current_setting('app.tenant_id', true)"); prev = c.fetchone()[0] or ""
    _set(tenant_id)
    try: yield
    finally: _set(prev)
