import secrets, re
from datetime import date
from django.db import connection, IntegrityError, transaction
from core.audit import audit
from core.crypto import sha256
from core.responses import ApiError
from apps.accounts.services import phone_or_400
from apps.accounts.models import SecretaryPermission

NF = lambda: ApiError(404, "NOT_FOUND", "غير موجود")
def rows(sql, p=()):
    with connection.cursor() as c:
        c.execute(sql, p); cols = [d[0] for d in c.description]; return [dict(zip(cols, r)) for r in c.fetchall()]
def one(sql, p=()):
    r = rows(sql, p); return r[0] if r else None
def ex(sql, p=()):
    with connection.cursor() as c: c.execute(sql, p); return c.rowcount
def ser(r):
    return {k: (str(v) if k.endswith("id") or k == "id" else (v.isoformat() if hasattr(v, "isoformat") else v)) for k, v in r.items()}

def can(user, perm):
    """teacher: everything in own tenant. secretary: only granted extra permissions."""
    if user.ctx_role == "teacher": return True
    return SecretaryPermission.objects.filter(membership__user_id=user.user_id, membership__tenant_id=user.ctx_tenant, membership__is_active=True, permission=perm).exists()
def need(user, perm):
    if not can(user, perm): raise ApiError(403, "FORBIDDEN", "ليس لديك صلاحية لهذا الإجراء")

# ---------- subjects / groups ----------
def create_subject(user, name):
    name = (name or "").strip()
    if not name: raise ApiError(400, "VALIDATION_ERROR", "اسم المادة مطلوب")
    try:
        with transaction.atomic(): r = one("INSERT INTO subjects(tenant_id,name) VALUES (%s,%s) RETURNING id,name,status", [user.ctx_tenant, name])
    except IntegrityError: raise ApiError(409, "DUPLICATE", "المادة موجودة بالفعل")
    return ser(r)
def list_subjects(user): return [ser(r) for r in rows("SELECT id,name,status FROM subjects WHERE tenant_id=%s AND status='active' ORDER BY name", [user.ctx_tenant])]

def _schedules(user, gid): return [ser(r) for r in rows("SELECT id,weekday,start_time::text AS start_time,end_time::text AS end_time FROM group_schedules WHERE tenant_id=%s AND group_id=%s AND valid_to IS NULL ORDER BY weekday,start_time", [user.ctx_tenant, gid])]
def _group(user, gid):
    g = one("""SELECT g.id,g.name,g.subject_id,s.name AS subject_name,g.stage,g.grade_level,g.location,g.monthly_fee_piasters,g.status,
                      (SELECT count(*) FROM group_enrollments e WHERE e.group_id=g.id AND e.ends_on IS NULL) AS student_count
               FROM groups g LEFT JOIN subjects s ON s.id=g.subject_id AND s.tenant_id=g.tenant_id WHERE g.tenant_id=%s AND g.id=%s""", [user.ctx_tenant, gid])
    if not g: raise NF()
    g = ser(g); g["schedules"] = _schedules(user, gid); return g

def _check_schedules(sch):
    for x in sch:
        if x["end_time"] <= x["start_time"]: raise ApiError(400, "VALIDATION_ERROR", "وقت النهاية يجب أن يكون بعد البداية")
def _set_schedules(user, gid, sch):
    ex("UPDATE group_schedules SET valid_to=current_date WHERE tenant_id=%s AND group_id=%s AND valid_to IS NULL", [user.ctx_tenant, gid])
    for x in sch:
        ex("INSERT INTO group_schedules(tenant_id,group_id,weekday,start_time,end_time) VALUES (%s,%s,%s,%s,%s)", [user.ctx_tenant, gid, x["weekday"], x["start_time"], x["end_time"]])

def create_group(user, d, ip=None):
    need(user, "groups.create")
    if d.get("monthly_fee_piasters", 0) and not can(user, "prices.edit"): raise ApiError(403, "FORBIDDEN", "ليس لديك صلاحية لهذا الإجراء")
    _check_schedules(d.get("schedules", []))
    if d.get("subject_id") and not one("SELECT 1 FROM subjects WHERE tenant_id=%s AND id=%s", [user.ctx_tenant, d["subject_id"]]): raise ApiError(400, "VALIDATION_ERROR", "المادة غير موجودة")
    r = one("""INSERT INTO groups(tenant_id,name,subject_id,stage,grade_level,location,monthly_fee_piasters,created_by) VALUES (%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id""",
            [user.ctx_tenant, d["name"].strip(), d.get("subject_id"), d["stage"], d["grade_level"], d.get("location") or None, d.get("monthly_fee_piasters", 0), user.user_id])
    _set_schedules(user, r["id"], d.get("schedules", []))
    audit("group.create", "group", r["id"], actor_user_id=user.user_id, actor_role=user.ctx_role, tenant_id=user.ctx_tenant, after={"name": d["name"]}, ip=ip)
    return _group(user, r["id"])

def update_group(user, gid, d, ip=None):
    old = _group(user, gid)
    if "monthly_fee_piasters" in d and d["monthly_fee_piasters"] != old["monthly_fee_piasters"]: need(user, "prices.edit")
    need(user, "groups.create")
    cols = [k for k in ("name", "stage", "grade_level", "location", "monthly_fee_piasters", "subject_id") if k in d]
    if cols: ex(f"UPDATE groups SET {','.join(c+'=%s' for c in cols)} WHERE tenant_id=%s AND id=%s", [d[c] for c in cols] + [user.ctx_tenant, gid])
    if "schedules" in d: _check_schedules(d["schedules"]); _set_schedules(user, gid, d["schedules"])
    new = _group(user, gid)
    audit("group.update", "group", gid, actor_user_id=user.user_id, actor_role=user.ctx_role, tenant_id=user.ctx_tenant, before={k: old[k] for k in cols}, after={k: new[k] for k in cols}, ip=ip)
    return new

def archive_group(user, gid, ip=None):
    g = _group(user, gid)
    if g["student_count"]: raise ApiError(409, "GROUP_NOT_EMPTY", "انقل الطلاب أو أنهِ تسجيلهم أولاً")
    ex("UPDATE groups SET status='archived' WHERE tenant_id=%s AND id=%s", [user.ctx_tenant, gid])
    audit("group.archive", "group", gid, actor_user_id=user.user_id, actor_role=user.ctx_role, tenant_id=user.ctx_tenant, ip=ip)

def list_groups(user, status="active"):
    ids = [r["id"] for r in rows("SELECT id FROM groups WHERE tenant_id=%s AND status=%s ORDER BY name", [user.ctx_tenant, status])]
    return [_group(user, i) for i in ids]
get_group = _group

# ---------- students ----------
def _next_code(tenant):
    r = one("SELECT COALESCE(max((substring(code from '^ST-(\\d+)$'))::int),1000)+1 AS n FROM students WHERE tenant_id=%s AND code ~ '^ST-\\d+$'", [tenant]); return f"ST-{r['n']}"

STUDENT_COLS = "id,code,full_name,student_phone_e164,parent_phone_e164,stage,grade_level,joined_on,status,teacher_notes"
def create_student(user, d, ip=None):
    parent = phone_or_400(d["parent_phone"]); sp = phone_or_400(d["student_phone"]) if d.get("student_phone") else None
    for _ in range(3):
        code = _next_code(user.ctx_tenant)
        try:
          with transaction.atomic():
            r = one(f"INSERT INTO students(tenant_id,code,full_name,student_phone_e164,parent_phone_e164,stage,grade_level,teacher_notes,created_by) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING {STUDENT_COLS}",
                    [user.ctx_tenant, code, d["full_name"].strip(), sp, parent, d.get("stage") or None, d.get("grade_level") or None, d.get("teacher_notes") or None, user.user_id]); break
        except IntegrityError: continue
    else: raise ApiError(409, "DUPLICATE", "تعذر إنشاء كود الطالب، حاول مرة أخرى")
    audit("student.create", "student", r["id"], actor_user_id=user.user_id, actor_role=user.ctx_role, tenant_id=user.ctx_tenant, after={"code": code}, ip=ip)
    if d.get("group_id"): enroll(user, r["id"], d["group_id"], ip=ip)
    return get_student(user, r["id"])

def get_student(user, sid):
    s = one(f"SELECT {STUDENT_COLS} FROM students WHERE tenant_id=%s AND id=%s", [user.ctx_tenant, sid])
    if not s: raise NF()
    s = ser(s)
    s["groups"] = [ser(r) for r in rows("SELECT g.id AS group_id,g.name,e.starts_on FROM group_enrollments e JOIN groups g ON g.tenant_id=e.tenant_id AND g.id=e.group_id WHERE e.tenant_id=%s AND e.student_id=%s AND e.ends_on IS NULL ORDER BY g.name", [user.ctx_tenant, sid])]
    return s

def list_students(user, q=None, group_id=None, status="active", limit=50, offset=0):
    limit = max(1, min(int(limit), 100)); sql = f"SELECT {STUDENT_COLS} FROM students s WHERE tenant_id=%s AND status=%s"; p = [user.ctx_tenant, status]
    if q:
        like = "%" + q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"; sql += " AND (full_name ILIKE %s OR code ILIKE %s OR parent_phone_e164 LIKE %s OR student_phone_e164 LIKE %s)"; p += [like, like, like, like]
    if group_id: sql += " AND EXISTS (SELECT 1 FROM group_enrollments e WHERE e.tenant_id=s.tenant_id AND e.student_id=s.id AND e.group_id=%s AND e.ends_on IS NULL)"; p.append(group_id)
    total = one(sql.replace(f"SELECT {STUDENT_COLS}", "SELECT count(*) AS n", 1), p)["n"]
    return {"items": [ser(r) for r in rows(sql + " ORDER BY full_name,code LIMIT %s OFFSET %s", p + [limit, int(offset)])], "total": total}

def update_student(user, sid, d, ip=None):
    need(user, "students.edit"); old = get_student(user, sid); sets = {}
    for k in ("full_name", "stage", "grade_level", "teacher_notes"):
        if k in d: sets[k] = d[k]
    if "parent_phone" in d: sets["parent_phone_e164"] = phone_or_400(d["parent_phone"])
    if "student_phone" in d: sets["student_phone_e164"] = phone_or_400(d["student_phone"]) if d["student_phone"] else None
    if sets:
        ex(f"UPDATE students SET {','.join(k+'=%s' for k in sets)} WHERE tenant_id=%s AND id=%s", list(sets.values()) + [user.ctx_tenant, sid])
        if "parent_phone_e164" in sets and sets["parent_phone_e164"] != old["parent_phone_e164"]:
            # a different parent number means the old verified link must not keep granting access
            ex("UPDATE parent_student_links SET status='revoked' WHERE tenant_id=%s AND student_id=%s AND status<>'revoked'", [user.ctx_tenant, sid])
    audit("student.update", "student", sid, actor_user_id=user.user_id, actor_role=user.ctx_role, tenant_id=user.ctx_tenant, before={k: old.get(k) for k in sets}, after={k: v for k, v in sets.items()}, ip=ip)
    return get_student(user, sid)

def archive_student(user, sid, restore=False, ip=None):
    get_student(user, sid)
    if restore: ex("UPDATE students SET status='active', archived_at=NULL, archived_by=NULL WHERE tenant_id=%s AND id=%s", [user.ctx_tenant, sid])
    else:
        ex("UPDATE group_enrollments SET ends_on=current_date WHERE tenant_id=%s AND student_id=%s AND ends_on IS NULL", [user.ctx_tenant, sid])
        ex("UPDATE student_qr_credentials SET revoked_at=now() WHERE tenant_id=%s AND student_id=%s AND revoked_at IS NULL", [user.ctx_tenant, sid])
        ex("UPDATE students SET status='archived', archived_at=now(), archived_by=%s WHERE tenant_id=%s AND id=%s", [user.user_id, user.ctx_tenant, sid])
    audit("student.restore" if restore else "student.archive", "student", sid, actor_user_id=user.user_id, actor_role=user.ctx_role, tenant_id=user.ctx_tenant, ip=ip)

# ---------- enrollment ----------
def enroll(user, sid, gid, fee_override=None, ip=None):
    s = get_student(user, sid); g = _group(user, gid)
    if s["status"] != "active" or g["status"] != "active": raise ApiError(409, "ARCHIVED", "السجل مؤرشف")
    if fee_override is not None: need(user, "prices.edit")
    try:
        with transaction.atomic(): ex("INSERT INTO group_enrollments(tenant_id,group_id,student_id,monthly_fee_override_piasters) VALUES (%s,%s,%s,%s)", [user.ctx_tenant, gid, sid, fee_override])
    except IntegrityError: raise ApiError(409, "ALREADY_ENROLLED", "الطالب مسجل في هذه المجموعة")
    audit("enrollment.add", "student", sid, actor_user_id=user.user_id, actor_role=user.ctx_role, tenant_id=user.ctx_tenant, after={"group_id": str(gid)}, ip=ip)
def unenroll(user, sid, gid, ip=None):
    n = ex("UPDATE group_enrollments SET ends_on=current_date WHERE tenant_id=%s AND student_id=%s AND group_id=%s AND ends_on IS NULL", [user.ctx_tenant, sid, gid])
    if not n: raise NF()
    audit("enrollment.end", "student", sid, actor_user_id=user.user_id, actor_role=user.ctx_role, tenant_id=user.ctx_tenant, after={"group_id": str(gid)}, ip=ip)
def transfer(user, sid, from_gid, to_gid, ip=None):
    get_student(user, sid); _group(user, to_gid)
    unenroll(user, sid, from_gid, ip); enroll(user, sid, to_gid, ip=ip)

# ---------- QR ----------
def issue_qr(user, sid, ip=None):
    s = get_student(user, sid)
    if s["status"] != "active": raise ApiError(409, "ARCHIVED", "السجل مؤرشف")
    ex("UPDATE student_qr_credentials SET revoked_at=now() WHERE tenant_id=%s AND student_id=%s AND revoked_at IS NULL", [user.ctx_tenant, sid])
    tok = secrets.token_urlsafe(16)   # 128-bit, shown once; DB keeps only the hash
    ex("INSERT INTO student_qr_credentials(tenant_id,student_id,token_hash,token_prefix) VALUES (%s,%s,%s,%s)", [user.ctx_tenant, sid, sha256(tok), tok[:6]])
    audit("qr.issue", "student", sid, actor_user_id=user.user_id, actor_role=user.ctx_role, tenant_id=user.ctx_tenant, ip=ip)
    return tok
def resolve_qr(user, tok):
    r = one("SELECT student_id FROM student_qr_credentials WHERE tenant_id=%s AND token_hash=%s AND revoked_at IS NULL", [user.ctx_tenant, sha256(tok or "")])
    if not r: raise NF()
    return get_student(user, r["student_id"])

# ---------- parent ----------
def parent_children(user):
    """Parent context is cross-tenant by design: only verified links of THIS user. No notes, no phone numbers of others."""
    return [ser(r) for r in rows("""SELECT s.id,s.code,s.full_name,s.grade_level,t.name AS teacher_name,
                (SELECT string_agg(g.name, '، ') FROM group_enrollments e JOIN groups g ON g.tenant_id=e.tenant_id AND g.id=e.group_id WHERE e.tenant_id=s.tenant_id AND e.student_id=s.id AND e.ends_on IS NULL) AS groups
            FROM parent_student_links l JOIN students s ON s.tenant_id=l.tenant_id AND s.id=l.student_id JOIN tenants t ON t.id=l.tenant_id
            WHERE l.parent_user_id=%s AND l.status='verified' AND s.status='active' ORDER BY t.name,s.full_name""", [user.user_id])]
