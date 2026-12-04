from core.rls import tenant_scope
from datetime import date, datetime, timedelta, time
from zoneinfo import ZoneInfo
from django.db import IntegrityError, transaction
from core.audit import audit
from core.crypto import sha256
from core.responses import ApiError
from apps.students.services import rows, one, ex, ser, need, can, get_student, NF

TZ = ZoneInfo("Africa/Cairo")
def err(status, code, msg): return ApiError(status, code, msg)
def A(user, action, entity, eid, **kw): audit(action, entity, eid, actor_user_id=user.user_id, actor_role=user.ctx_role, tenant_id=user.ctx_tenant, **kw)

SESSION_SQL = """SELECT cs.id,cs.group_id,g.name AS group_name,cs.session_date,cs.starts_at,cs.ends_at,cs.status,cs.is_makeup,cs.cancel_reason,cs.rescheduled_to,cs.present_count,cs.absent_count
                 FROM class_sessions cs JOIN groups g ON g.tenant_id=cs.tenant_id AND g.id=cs.group_id WHERE cs.tenant_id=%s"""
def get_session(user, sid, lock=None):
    r = one(SESSION_SQL + " AND cs.id=%s" + (f" FOR {lock} OF cs" if lock else ""), [user.ctx_tenant, sid])
    if not r: raise NF()
    return r
def expected(user, s):
    return rows("""SELECT st.id,st.code,st.full_name FROM group_enrollments e JOIN students st ON st.tenant_id=e.tenant_id AND st.id=e.student_id
                   WHERE e.tenant_id=%s AND e.group_id=%s AND e.starts_on<=%s AND (e.ends_on IS NULL OR e.ends_on>=%s) AND st.status='active' ORDER BY st.full_name""",
                [user.ctx_tenant, s["group_id"], s["session_date"], s["session_date"]])

# ---------- sessions ----------
def list_sessions(user, d=None, group_id=None, status=None):
    sql, p = SESSION_SQL, [user.ctx_tenant]
    if d: sql += " AND cs.session_date=%s"; p.append(d)
    if group_id: sql += " AND cs.group_id=%s"; p.append(group_id)
    if status: sql += " AND cs.status=%s"; p.append(status)
    return [ser(r) for r in rows(sql + " ORDER BY cs.starts_at LIMIT 500", p)]

def generate(user, group_id, d_from, d_to, ip=None):
    """Create sessions from the group's weekly schedule for [from, to]. Re-running creates nothing new (unique slot)."""
    if d_to < d_from or (d_to - d_from).days > 92: raise err(400, "VALIDATION_ERROR", "المدى يجب ألا يتجاوز 3 شهور")
    if not one("SELECT 1 FROM groups WHERE tenant_id=%s AND id=%s AND status='active'", [user.ctx_tenant, group_id]): raise NF()
    sch = rows("SELECT id,weekday,start_time,end_time FROM group_schedules WHERE tenant_id=%s AND group_id=%s AND valid_to IS NULL", [user.ctx_tenant, group_id])
    made = 0; d = d_from
    while d <= d_to:
        wd = (d.weekday() + 2) % 7          # python Mon=0 ... Sun=6 ; spec Sat=0
        for x in sch:
            if x["weekday"] == wd:
                st = datetime.combine(d, x["start_time"], TZ); en = datetime.combine(d, x["end_time"], TZ)
                try:
                    with transaction.atomic():
                        ex("INSERT INTO class_sessions(tenant_id,group_id,schedule_id,session_date,starts_at,ends_at) VALUES (%s,%s,%s,%s,%s,%s)", [user.ctx_tenant, group_id, x["id"], d, st, en]); made += 1
                except IntegrityError: pass
        d += timedelta(days=1)
    A(user, "session.generate", "group", group_id, after={"from": str(d_from), "to": str(d_to), "created": made}, ip=ip)
    return made

def create_makeup(user, group_id, day, start, end, ip=None):
    if end <= start: raise err(400, "VALIDATION_ERROR", "وقت النهاية يجب أن يكون بعد البداية")
    if not one("SELECT 1 FROM groups WHERE tenant_id=%s AND id=%s AND status='active'", [user.ctx_tenant, group_id]): raise NF()
    try:
        with transaction.atomic():
            r = one("INSERT INTO class_sessions(tenant_id,group_id,session_date,starts_at,ends_at,is_makeup) VALUES (%s,%s,%s,%s,%s,true) RETURNING id", [user.ctx_tenant, group_id, day, datetime.combine(day, start, TZ), datetime.combine(day, end, TZ)])
    except IntegrityError: raise err(409, "SESSION_EXISTS", "توجد حصة في هذا الموعد")
    A(user, "session.makeup", "session", r["id"], ip=ip); return ser(get_session(user, r["id"]))

def cancel(user, sid, reason, ip=None):
    s = get_session(user, sid, "UPDATE")
    if len((reason or "").strip()) < 3: raise err(400, "VALIDATION_ERROR", "سبب الإلغاء مطلوب")
    if s["status"] in ("attendance_closed", "cancelled", "rescheduled"): raise err(409, "SESSION_STATE", "لا يمكن إلغاء هذه الحصة")
    ex("UPDATE class_sessions SET status='cancelled', cancel_reason=%s WHERE tenant_id=%s AND id=%s", [reason.strip(), user.ctx_tenant, sid])
    A(user, "session.cancel", "session", sid, before={"status": s["status"]}, after={"reason": reason.strip()}, ip=ip)
    return ser(get_session(user, sid))

def reschedule(user, sid, day, start, end, reason, ip=None):
    s = get_session(user, sid, "UPDATE")
    if len((reason or "").strip()) < 3: raise err(400, "VALIDATION_ERROR", "السبب مطلوب")
    if s["status"] != "scheduled": raise err(409, "SESSION_STATE", "يمكن تأجيل الحصة المجدولة فقط")
    if end <= start: raise err(400, "VALIDATION_ERROR", "وقت النهاية يجب أن يكون بعد البداية")
    try:
        with transaction.atomic():
            n = one("INSERT INTO class_sessions(tenant_id,group_id,session_date,starts_at,ends_at,is_makeup) VALUES (%s,%s,%s,%s,%s,true) RETURNING id", [user.ctx_tenant, s["group_id"], day, datetime.combine(day, start, TZ), datetime.combine(day, end, TZ)])
    except IntegrityError: raise err(409, "SESSION_EXISTS", "توجد حصة في هذا الموعد")
    ex("UPDATE class_sessions SET status='rescheduled', rescheduled_to=%s, cancel_reason=%s WHERE tenant_id=%s AND id=%s", [n["id"], reason.strip(), user.ctx_tenant, sid])
    A(user, "session.reschedule", "session", sid, after={"to": str(n["id"]), "reason": reason.strip()}, ip=ip)
    return ser(get_session(user, n["id"]))

# ---------- attendance ----------
def open_attendance(user, sid, ip=None):
    s = get_session(user, sid, "UPDATE")
    if s["status"] == "in_progress": return view(user, sid)                  # idempotent
    if s["status"] != "scheduled": raise err(409, "SESSION_STATE", "لا يمكن فتح الحضور لهذه الحصة")
    ex("UPDATE class_sessions SET status='in_progress', attendance_opened_by=%s, attendance_opened_at=now() WHERE tenant_id=%s AND id=%s", [user.user_id, user.ctx_tenant, sid])
    A(user, "attendance.open", "session", sid, ip=ip); return view(user, sid)

def _counts(user, s):
    exp = len(expected(user, s)); pr = one("SELECT count(*) AS n FROM attendance_records WHERE tenant_id=%s AND session_id=%s AND status='present'", [user.ctx_tenant, s["id"]])["n"]
    return {"present": pr, "expected": exp}

def _guard_open(s):
    if s["status"] == "attendance_closed": raise err(422, "SESSION_CLOSED", "تم إغلاق حضور هذه الحصة")
    if s["status"] != "in_progress": raise err(422, "SESSION_NOT_STARTED", "افتح الحضور أولاً")

def _record(user, s, student, source, reason, ip):
    enrolled = {str(x["id"]) for x in expected(user, s)}
    if str(student["id"]) not in enrolled: raise err(422, "STUDENT_NOT_IN_GROUP", "الطالب ليس في هذه المجموعة")
    n = ex("INSERT INTO attendance_records(tenant_id,session_id,student_id,status,source,marked_by,manual_reason) VALUES (%s,%s,%s,'present',%s,%s,%s) ON CONFLICT (session_id,student_id) DO NOTHING",
           [user.ctx_tenant, s["id"], student["id"], source, user.user_id, reason])
    info = {"id": str(student["id"]), "code": student["code"], "full_name": student["full_name"]}
    if n == 0: raise ApiError(409, "ATTENDANCE_ALREADY_RECORDED", f"تم تسجيل حضور {student['full_name']} بالفعل", {"student": [info["full_name"]]})
    if source == "manual": A(user, "attendance.manual", "student", student["id"], after={"session_id": str(s["id"]), "reason": reason}, ip=ip)
    return {"student": info, "status": "present", "already_recorded": False, "counts": _counts(user, s)}

def scan(user, sid, qr, ip=None):
    s = get_session(user, sid, "SHARE"); _guard_open(s)
    tok = (qr or "").strip()
    if tok.startswith("mq1."): tok = tok[4:]
    r = one("""SELECT st.id,st.code,st.full_name FROM student_qr_credentials q JOIN students st ON st.tenant_id=q.tenant_id AND st.id=q.student_id
               WHERE q.tenant_id=%s AND q.token_hash=%s AND q.revoked_at IS NULL AND st.status='active'""", [user.ctx_tenant, sha256(tok)])
    if not r: raise err(422, "QR_INVALID", "الكود غير صالح")                 # other tenant, revoked, unknown: all look the same
    return _record(user, s, r, "qr", None, ip)

def manual(user, sid, student_id, reason, ip=None):
    s = get_session(user, sid, "SHARE"); _guard_open(s)
    if len((reason or "").strip()) < 3: raise err(400, "VALIDATION_ERROR", "سبب التسجيل اليدوي مطلوب")
    st = one("SELECT id,code,full_name FROM students WHERE tenant_id=%s AND id=%s AND status='active'", [user.ctx_tenant, student_id])
    if not st: raise NF()
    return _record(user, s, st, "manual", reason.strip(), ip)

def view(user, sid):
    s = get_session(user, sid); exp = expected(user, s)
    recs = {str(r["student_id"]): r for r in rows("SELECT student_id,id,status,source,marked_at FROM attendance_records WHERE tenant_id=%s AND session_id=%s", [user.ctx_tenant, sid])}
    items = []
    for x in exp:
        r = recs.pop(str(x["id"]), None)
        items.append({"student_id": str(x["id"]), "code": x["code"], "full_name": x["full_name"], "attendance_id": str(r["id"]) if r else None, "status": r["status"] if r else None, "source": r["source"] if r else None})
    return {"session": ser(s), "items": items, "counts": {"present": sum(1 for i in items if i["status"] == "present"), "absent": sum(1 for i in items if i["status"] == "absent"), "unmarked": sum(1 for i in items if i["status"] is None), "expected": len(exp)}}

AUTO_REASON = "غياب تلقائي عند إغلاق الحصة"
def close(user, sid, ip=None):
    s = get_session(user, sid, "UPDATE")
    if s["status"] == "attendance_closed": return view(user, sid)                 # idempotent
    if s["status"] != "in_progress": raise err(409, "SESSION_STATE", "افتح الحضور قبل إغلاقه")
    ex("""INSERT INTO attendance_records(tenant_id,session_id,student_id,status,source,marked_by,manual_reason)
          SELECT %s,%s,e.student_id,'absent','manual',%s,%s FROM group_enrollments e JOIN students st ON st.tenant_id=e.tenant_id AND st.id=e.student_id
          WHERE e.tenant_id=%s AND e.group_id=%s AND e.starts_on<=%s AND (e.ends_on IS NULL OR e.ends_on>=%s) AND st.status='active'
          ON CONFLICT (session_id,student_id) DO NOTHING""", [user.ctx_tenant, sid, user.user_id, AUTO_REASON, user.ctx_tenant, s["group_id"], s["session_date"], s["session_date"]])
    c = one("SELECT count(*) FILTER (WHERE status='present') AS p, count(*) FILTER (WHERE status='absent') AS a FROM attendance_records WHERE tenant_id=%s AND session_id=%s", [user.ctx_tenant, sid])
    ex("UPDATE class_sessions SET status='attendance_closed', attendance_closed_by=%s, attendance_closed_at=now(), present_count=%s, absent_count=%s WHERE tenant_id=%s AND id=%s", [user.user_id, c["p"], c["a"], user.ctx_tenant, sid])
    A(user, "attendance.close", "session", sid, after={"present": c["p"], "absent": c["a"]}, ip=ip); return view(user, sid)

def correct(user, att_id, status, reason, ip=None):
    if not can(user, "attendance.correct"): raise ApiError(403, "FORBIDDEN", "ليس لديك صلاحية لهذا الإجراء")
    if status not in ("present", "absent"): raise err(400, "VALIDATION_ERROR", "حالة غير صحيحة")
    if len((reason or "").strip()) < 3: raise err(400, "VALIDATION_ERROR", "سبب التصحيح مطلوب")
    r = one("SELECT id,session_id,student_id,status FROM attendance_records WHERE tenant_id=%s AND id=%s", [user.ctx_tenant, att_id])
    if not r: raise NF()
    s = get_session(user, r["session_id"], "UPDATE")
    if r["status"] == status: raise err(409, "NO_CHANGE", "الحالة كما هي")
    ex("INSERT INTO attendance_corrections(tenant_id,attendance_id,old_status,new_status,reason,corrected_by) VALUES (%s,%s,%s,%s,%s,%s)", [user.ctx_tenant, att_id, r["status"], status, reason.strip(), user.user_id])
    ex("UPDATE attendance_records SET status=%s WHERE tenant_id=%s AND id=%s", [status, user.ctx_tenant, att_id])
    if s["status"] == "attendance_closed":
        c = one("SELECT count(*) FILTER (WHERE status='present') AS p, count(*) FILTER (WHERE status='absent') AS a FROM attendance_records WHERE tenant_id=%s AND session_id=%s", [user.ctx_tenant, s["id"]])
        ex("UPDATE class_sessions SET present_count=%s, absent_count=%s WHERE tenant_id=%s AND id=%s", [c["p"], c["a"], user.ctx_tenant, s["id"]])
    A(user, "attendance.correct", "attendance", att_id, before={"status": r["status"]}, after={"status": status, "reason": reason.strip()}, ip=ip)
    return {"attendance_id": str(att_id), "status": status}

# ---------- absentees / follow-ups ----------
def absentees(user, sid):
    s = get_session(user, sid)
    if s["status"] != "attendance_closed": raise err(409, "SESSION_STATE", "أغلق الحضور أولاً")
    return [ser(r) for r in rows("""SELECT st.id AS student_id,st.code,st.full_name,st.parent_phone_e164,st.student_phone_e164,
              f.outcome AS last_outcome,f.method AS last_method,f.attempted_at AS last_attempt_at,
              (SELECT count(*) FROM absence_follow_ups x WHERE x.tenant_id=a.tenant_id AND x.session_id=a.session_id AND x.student_id=a.student_id) AS attempts
          FROM attendance_records a JOIN students st ON st.tenant_id=a.tenant_id AND st.id=a.student_id
          LEFT JOIN LATERAL (SELECT outcome,method,attempted_at FROM absence_follow_ups x WHERE x.tenant_id=a.tenant_id AND x.session_id=a.session_id AND x.student_id=a.student_id ORDER BY attempted_at DESC LIMIT 1) f ON true
          WHERE a.tenant_id=%s AND a.session_id=%s AND a.status='absent' ORDER BY st.full_name""", [user.ctx_tenant, sid])]

METHODS = {"call", "whatsapp", "other"}; OUTCOMES = {"not_followed", "informed", "no_answer", "phone_unavailable", "will_call_later", "excused"}
def follow_up(user, sid, student_id, method, outcome, note, ip=None):
    if method not in METHODS or outcome not in OUTCOMES: raise err(400, "VALIDATION_ERROR", "قيمة غير صحيحة")
    s = get_session(user, sid)
    if not one("SELECT 1 FROM attendance_records WHERE tenant_id=%s AND session_id=%s AND student_id=%s AND status='absent'", [user.ctx_tenant, sid, student_id]): raise NF()
    r = one("INSERT INTO absence_follow_ups(tenant_id,session_id,student_id,method,outcome,note,attempted_by) VALUES (%s,%s,%s,%s,%s,%s,%s) RETURNING id", [user.ctx_tenant, sid, student_id, method, outcome, (note or None), user.user_id])
    A(user, "absence.follow_up", "student", student_id, after={"session_id": str(sid), "outcome": outcome}, ip=ip); return {"id": str(r["id"])}

# ---------- parent ----------
def _parent_child_attendance(user, student_id):
    if not one("SELECT 1 FROM parent_student_links WHERE parent_user_id=%s AND student_id=%s AND status='verified'", [user.user_id, student_id]): raise NF()
    recs = [ser(r) for r in rows("""SELECT cs.session_date,g.name AS group_name,a.status FROM attendance_records a JOIN class_sessions cs ON cs.tenant_id=a.tenant_id AND cs.id=a.session_id
        JOIN groups g ON g.tenant_id=cs.tenant_id AND g.id=cs.group_id WHERE a.student_id=%s AND cs.status='attendance_closed' ORDER BY cs.session_date DESC LIMIT 200""", [student_id])]
    return {"records": recs, "present": sum(r["status"] == "present" for r in recs), "absent": sum(r["status"] == "absent" for r in recs)}

def parent_child_attendance(user, student_id):
    """Verified parent link is checked first; only then is the child's tenant opened for reading (RLS tenant scope)."""
    if not one("SELECT 1 FROM parent_student_links WHERE parent_user_id=%s AND student_id=%s AND status='verified'", [user.user_id, student_id]): raise NF()
    t = one("SELECT tenant_id FROM students WHERE id=%s", [student_id])["tenant_id"]
    with tenant_scope(t): return _parent_child_attendance(user, student_id)
