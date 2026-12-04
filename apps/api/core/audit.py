import json
from django.db import connection
def audit(action, entity_type, entity_id=None, *, actor_user_id=None, actor_role=None, tenant_id=None, before=None, after=None, ip=None, request_id=None):
    with connection.cursor() as c:
        c.execute("INSERT INTO audit_logs(actor_user_id,actor_role,tenant_id,action,entity_type,entity_id,before,after,ip,request_id) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                  [actor_user_id, actor_role, tenant_id, action, entity_type, str(entity_id) if entity_id else None,
                   json.dumps(before) if before else None, json.dumps(after) if after else None, ip, request_id])
