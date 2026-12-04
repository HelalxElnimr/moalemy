from core.rls import tenant_scope
"""Administration. Least privilege: a regular admin has only the permissions a super admin gave (admin_permissions).
An admin NEVER reads a teacher's students/payments except through an explicit, time-limited, logged support grant."""
from datetime import timedelta
from django.db import transaction
from django.utils import timezone
from core.audit import audit
from core.responses import ApiError
from apps.students.services import rows, one, ex, ser, NF
from apps.accounts.services import revoke_sessions, create_admin

PERMS = ["users.manage", "teachers.create", "support.handle", "audit.view", "stats.view"]
SCOPES = {"read_students", "read_finance"}
SETTINGS = {"registration_open": bool, "maintenance_message": str, "support_phone": str}
OPERATIONAL_AUDIT = ("auth.%", "admin.%", "superadmin.%", "support.%")      # what a regular admin with audit.view may see (never finance/student actions)
def E(s, c, m): return ApiError(s, c, m)
def A(user, action, entity, eid, **kw): audit(action, entity, eid, actor_user_id=user.user_id, actor_role=user.ctx_role, tenant_id=kw.pop("tenant_id", None), **kw)

def can(user, perm):
    if user.ctx_role == "super_admin": return True
    return user.ctx_role == "admin" and bool(one("SELECT 1 FROM admin_permissions WHERE user_id=%s AND permission=%s", [user.user_id, perm]))
def need(user, perm):
    if not can(user, perm): raise E(403, "FORBIDDEN", "ليس لديك صلاحية لهذا الإجراء")

# ---------- accounts ----------
def roles_of(uid):
    r = [x["role"] for x in rows("SELECT role::text FROM platform_role_assignments WHERE user_id=%s", [uid])]
    r += [x["role"] for x in rows("SELECT DISTINCT role::text FROM tenant_memberships WHERE user_id=%s", [uid])]
    if one("SELECT 1 FROM parent_student_links WHERE parent_user_id=%s AND status='verified' LIMIT 1", [uid]): r.append("parent")
    return sorted(set(r))
def search_users(user, q=None, role=None, limit=50):
    need(user, "users.manage")
    sql, p = "SELECT id,full_name,phone_e164,is_active,created_at FROM users WHERE true", []
    if q: sql += " AND (full_name ILIKE %s OR phone_e164 LIKE %s)"; p += [f"%{q}%", f"%{q}%"]
    out = []
    for r in rows(sql + " ORDER BY created_at DESC LIMIT %s", p + [min(int(limit), 100)]):
        r["roles"] = roles_of(r["id"])
        if user.ctx_role == "admin" and ({"admin", "super_admin"} & set(r["roles"])): continue   # a regular admin does not even list admin accounts
        if role and role not in r["roles"]: continue
        out.append(ser(r))
    return out
def set_user_active(user, uid, active, reason, ip=None):
    need(user, "users.manage")
    if not (reason or "").strip(): raise E(400, "VALIDATION_ERROR", "السبب مطلوب")
    if str(uid) == str(user.user_id): raise E(400, "SELF_ACTION", "لا يمكنك تعديل حسابك")
    t = one("SELECT id,is_active FROM users WHERE id=%s", [uid])
    if not t: raise NF()
    roles = roles_of(uid)
    if "super_admin" in roles:
        if user.ctx_role != "super_admin": raise E(403, "FORBIDDEN", "ليس لديك صلاحية لهذا الإجراء")
        if not active and one("SELECT count(*) AS n FROM platform_role_assignments a JOIN users u ON u.id=a.user_id WHERE a.role='super_admin' AND u.is_active AND u.id<>%s", [uid])["n"] == 0:
            raise E(409, "LAST_SUPER_ADMIN", "لا يمكن تعطيل آخر سوبر أدمن")
    elif "admin" in roles and user.ctx_role != "super_admin": raise E(403, "FORBIDDEN", "إدارة الأدمن للسوبر أدمن فقط")
    with transaction.atomic():
        ex("UPDATE users SET is_active=%s,updated_at=now() WHERE id=%s", [active, uid])
        if not active: revoke_sessions(uid)
        A(user, "admin.user_enable" if active else "admin.user_disable", "user", str(uid), before={"is_active": t["is_active"]}, after={"is_active": active, "reason": reason[:200]}, ip=ip)
    return {"id": str(uid), "is_active": active}

def list_teachers(user, q=None):
    if not (can(user, "users.manage") or can(user, "teachers.create") or can(user, "stats.view")): raise E(403, "FORBIDDEN", "ليس لديك صلاحية لهذا الإجراء")
    sql = """SELECT t.id AS tenant_id,t.name AS tenant_name,t.status::text AS tenant_status,u.id AS user_id,u.full_name,u.phone_e164,u.is_active,t.created_at,
       (SELECT tc.students_count FROM tenant_counts() tc WHERE tc.tenant_id=t.id) AS students_count,
       (SELECT count(*) FROM tenant_memberships m WHERE m.tenant_id=t.id AND m.role='secretary' AND m.is_active) AS secretaries_count
       FROM tenants t JOIN users u ON u.id=t.owner_user_id WHERE true"""
    p = []
    if q: sql += " AND (u.full_name ILIKE %s OR t.name ILIKE %s OR u.phone_e164 LIKE %s)"; p = [f"%{q}%"] * 3
    return [ser(r) for r in rows(sql + " ORDER BY t.created_at DESC LIMIT 200", p)]      # counts only: no student names, no money
def stats(user):
    need(user, "stats.view")
    return {"teachers": one("SELECT count(*) AS n FROM tenants")["n"], "active_teachers": one("SELECT count(*) AS n FROM tenants t JOIN users u ON u.id=t.owner_user_id WHERE u.is_active AND t.status='active'")["n"],
            "students": one("SELECT students AS n FROM platform_counts()")["n"], "secretaries": one("SELECT count(*) AS n FROM tenant_memberships WHERE role='secretary' AND is_active")["n"],
            "parents": one("SELECT count(DISTINCT parent_user_id) AS n FROM parent_student_links WHERE status='verified'")["n"],
            "open_support_requests": one("SELECT count(*) AS n FROM support_requests WHERE status<>'closed'")["n"],
            "new_teachers_30d": one("SELECT count(*) AS n FROM tenants WHERE created_at > now() - interval '30 days'")["n"]}

# ---------- super admin: admins ----------
def list_admins(user):
    out = []
    for r in rows("SELECT u.id,u.full_name,u.phone_e164,u.is_active,a.role::text AS role FROM platform_role_assignments a JOIN users u ON u.id=a.user_id ORDER BY u.created_at"):
        r["permissions"] = [x["permission"] for x in rows("SELECT permission FROM admin_permissions WHERE user_id=%s ORDER BY permission", [r["id"]])]; out.append(ser(r))
    return out
def create_admin_with_perms(user, name, phone, password, role, perms, ip=None):
    perms = perms or []
    if any(x not in PERMS for x in perms): raise E(400, "VALIDATION_ERROR", "صلاحية غير معروفة")
    with transaction.atomic():
        u, uri = create_admin(user.user_id, name, phone, password, role, ip)
        for x in (perms if role == "admin" else []): ex("INSERT INTO admin_permissions(user_id,permission,granted_by) VALUES (%s,%s,%s)", [u.id, x, user.user_id])
    return {"user_id": str(u.id), "totp_provisioning_uri": uri}
def update_admin(user, uid, perms=None, active=None, ip=None):
    r = one("SELECT a.role::text AS role FROM platform_role_assignments a WHERE a.user_id=%s", [uid])
    if not r or r["role"] != "admin": raise NF()
    with transaction.atomic():
        if perms is not None:
            if any(x not in PERMS for x in perms): raise E(400, "VALIDATION_ERROR", "صلاحية غير معروفة")
            old = [x["permission"] for x in rows("SELECT permission FROM admin_permissions WHERE user_id=%s", [uid])]
            ex("DELETE FROM admin_permissions WHERE user_id=%s", [uid])
            for x in perms: ex("INSERT INTO admin_permissions(user_id,permission,granted_by) VALUES (%s,%s,%s)", [uid, x, user.user_id])
            A(user, "superadmin.admin_permissions", "user", str(uid), before={"permissions": sorted(old)}, after={"permissions": sorted(perms)}, ip=ip)
        if active is not None:
            ex("UPDATE users SET is_active=%s,updated_at=now() WHERE id=%s", [active, uid])
            if not active: revoke_sessions(uid)
            A(user, "superadmin.admin_enable" if active else "superadmin.admin_disable", "user", str(uid), after={"is_active": active}, ip=ip)
    return [a for a in list_admins(user) if a["id"] == str(uid)][0]

# ---------- settings ----------
def get_settings(public=False):
    d = {"registration_open": True, "maintenance_message": "", "support_phone": ""}
    import json
    for r in rows("SELECT key,value FROM platform_settings"): d[r["key"]] = json.loads(r["value"]) if isinstance(r["value"], str) else r["value"]
    return {k: d[k] for k in ("registration_open", "maintenance_message")} if public else d
def put_settings(user, data, ip=None):
    for k, v in data.items():
        if k not in SETTINGS or not isinstance(v, SETTINGS[k]): raise E(400, "VALIDATION_ERROR", f"إعداد غير صحيح: {k}")
        if isinstance(v, str) and len(v) > 300: raise E(400, "VALIDATION_ERROR", "النص طويل")
    import json
    before = get_settings()
    with transaction.atomic():
        for k, v in data.items(): ex("INSERT INTO platform_settings(key,value,updated_by) VALUES (%s,%s::jsonb,%s) ON CONFLICT (key) DO UPDATE SET value=EXCLUDED.value,updated_by=EXCLUDED.updated_by,updated_at=now()", [k, json.dumps(v), user.user_id])
        A(user, "superadmin.settings", "platform_settings", None, before={k: before[k] for k in data}, after=data, ip=ip)
    return get_settings()
def registration_open(): return bool(get_settings()["registration_open"])

# ---------- audit ----------
def audit_logs(user, action=None, tenant_id=None, actor=None, before_id=None, limit=50):
    if user.ctx_role != "super_admin": need(user, "audit.view")
    sql, p = "SELECT l.id,l.at,l.actor_user_id,u.full_name AS actor_name,l.actor_role,l.tenant_id,l.action,l.entity_type,l.entity_id,l.before,l.after FROM audit_logs l LEFT JOIN users u ON u.id=l.actor_user_id WHERE true", []
    if user.ctx_role != "super_admin": sql += " AND (" + " OR ".join(["l.action LIKE %s"] * len(OPERATIONAL_AUDIT)) + ")"; p += list(OPERATIONAL_AUDIT)
    if action: sql += " AND l.action LIKE %s"; p.append(action.replace("%", "") + "%")
    if tenant_id: sql += " AND l.tenant_id=%s"; p.append(tenant_id)
    if actor: sql += " AND l.actor_user_id=%s"; p.append(actor)
    if before_id: sql += " AND l.id<%s"; p.append(int(before_id))
    out = rows(sql + " ORDER BY l.id DESC LIMIT %s", p + [min(int(limit), 200)])
    return {"items": [ser({**r, "id": str(r["id"])}) | {"before": r["before"], "after": r["after"]} for r in out], "next_before": str(out[-1]["id"]) if len(out) == min(int(limit), 200) else None}

# ---------- support ----------
def create_request(user, subject, body, ip=None):
    r = one("INSERT INTO support_requests(tenant_id,requester_user_id,subject,body) VALUES (%s,%s,%s,%s) RETURNING id", [user.ctx_tenant, user.user_id, subject.strip(), body.strip()])
    A(user, "support.request_create", "support_request", str(r["id"]), tenant_id=user.ctx_tenant, ip=ip); return {"id": str(r["id"]), "status": "open"}
def my_requests(user):
    return [ser(r) | {"grants": [ser(g) for g in rows("SELECT id,scope,expires_at,revoked_at,(SELECT full_name FROM users WHERE id=admin_user_id) AS admin_name FROM support_access_grants WHERE support_request_id=%s ORDER BY created_at", [r["id"]])]}
            for r in rows("SELECT id,subject,status,created_at FROM support_requests WHERE requester_user_id=%s ORDER BY created_at DESC LIMIT 50", [user.user_id])]
def list_requests(user, status=None):
    need(user, "support.handle")
    sql, p = "SELECT r.id,r.tenant_id,t.name AS tenant_name,u.full_name AS requester,r.subject,r.body,r.status,r.assigned_admin,r.created_at FROM support_requests r JOIN users u ON u.id=r.requester_user_id LEFT JOIN tenants t ON t.id=r.tenant_id WHERE true", []
    if status: sql += " AND r.status=%s"; p.append(status)
    return [ser(r) for r in rows(sql + " ORDER BY r.created_at DESC LIMIT 100", p)]
def update_request(user, rid, status=None, take=False, ip=None):
    need(user, "support.handle")
    if not one("SELECT 1 FROM support_requests WHERE id=%s", [rid]): raise NF()
    if status:
        if status not in ("open", "in_progress", "closed"): raise E(400, "VALIDATION_ERROR", "حالة غير صحيحة")
        ex("UPDATE support_requests SET status=%s WHERE id=%s", [status, rid])
        if status == "closed": ex("UPDATE support_access_grants SET revoked_at=now() WHERE support_request_id=%s AND revoked_at IS NULL", [rid])      # closing the ticket ends all access
    if take: ex("UPDATE support_requests SET assigned_admin=%s, status=CASE WHEN status='open' THEN 'in_progress' ELSE status END WHERE id=%s", [user.user_id, rid])
    A(user, "admin.support_update", "support_request", str(rid), after={"status": status, "take": take}, ip=ip)
    return ser(one("SELECT id,status,assigned_admin FROM support_requests WHERE id=%s", [rid]))
def _grant(admin_id, rid, scope, hours, granted_by, reason=None):
    if scope not in SCOPES: raise E(400, "VALIDATION_ERROR", "نطاق غير متاح")
    if not (1 <= int(hours) <= 72): raise E(400, "VALIDATION_ERROR", "المدة من 1 إلى 72 ساعة")
    r = one("SELECT tenant_id,status FROM support_requests WHERE id=%s", [rid])
    if not r or not r["tenant_id"]: raise NF()
    if r["status"] == "closed": raise E(409, "REQUEST_CLOSED", "الطلب مغلق")
    return r, one("INSERT INTO support_access_grants(tenant_id,admin_user_id,support_request_id,scope,granted_by,expires_at,reason) VALUES (%s,%s,%s,%s,%s,%s,%s) RETURNING id,expires_at",
                  [r["tenant_id"], admin_id, rid, scope, granted_by, timezone.now() + timedelta(hours=int(hours)), reason])
def teacher_grant(user, rid, scope, hours, ip=None):
    r = one("SELECT tenant_id,assigned_admin FROM support_requests WHERE id=%s AND requester_user_id=%s", [rid, user.user_id])
    if not r or str(r["tenant_id"]) != str(user.ctx_tenant) or user.ctx_role != "teacher": raise NF()
    if not r["assigned_admin"]: raise E(409, "NOT_ASSIGNED", "لم يُسند الطلب لأدمن بعد")
    _, g = _grant(r["assigned_admin"], rid, scope, hours, user.user_id)
    A(user, "support.grant_create", "support_access_grant", str(g["id"]), tenant_id=user.ctx_tenant, after={"scope": scope, "hours": hours, "admin": str(r["assigned_admin"])}, ip=ip); return ser(g)
def teacher_revoke(user, gid, ip=None):
    n = ex("UPDATE support_access_grants SET revoked_at=now() WHERE id=%s AND tenant_id=%s AND revoked_at IS NULL", [gid, user.ctx_tenant])
    if not n: raise NF()
    A(user, "support.grant_revoke", "support_access_grant", str(gid), tenant_id=user.ctx_tenant, ip=ip); return {"revoked": True}
def policy_grant(user, rid, admin_id, scope, hours, reason, ip=None):
    if not (reason or "").strip(): raise E(400, "VALIDATION_ERROR", "السبب مطلوب")
    if not one("SELECT 1 FROM platform_role_assignments WHERE user_id=%s AND role='admin'", [admin_id]): raise E(400, "VALIDATION_ERROR", "أدمن غير موجود")
    r, g = _grant(admin_id, rid, scope, hours, user.user_id, reason)
    A(user, "superadmin.support_grant", "support_access_grant", str(g["id"]), tenant_id=r["tenant_id"], after={"scope": scope, "hours": hours, "admin": str(admin_id), "reason": reason[:200]}, ip=ip); return ser(g)
def _check_access(user, rid, scope):
    need(user, "support.handle")
    g = one("SELECT g.tenant_id FROM support_access_grants g WHERE g.support_request_id=%s AND g.admin_user_id=%s AND g.scope=%s AND g.revoked_at IS NULL AND g.expires_at>now() ORDER BY g.expires_at DESC LIMIT 1", [rid, user.user_id, scope])
    if not g: raise E(403, "NO_SUPPORT_GRANT", "لا يوجد تصريح دعم ساري لهذه البيانات")
    return g["tenant_id"]
def support_students(user, rid, ip=None):
    t = _check_access(user, rid, "read_students"); A(user, "admin.support_access", "support_request", str(rid), tenant_id=t, after={"scope": "read_students"}, ip=ip)
    with tenant_scope(t): return [ser(r) for r in rows("SELECT id,code,full_name,status::text AS status FROM students WHERE tenant_id=%s ORDER BY full_name LIMIT 500", [t])]
def support_dues(user, rid, ip=None):
    t = _check_access(user, rid, "read_finance"); A(user, "admin.support_access", "support_request", str(rid), tenant_id=t, after={"scope": "read_finance"}, ip=ip)
    from apps.finance.services import charges
    class U: pass
    u = U(); u.ctx_tenant = t; u.user_id = user.user_id
    with tenant_scope(t): return charges(u)
