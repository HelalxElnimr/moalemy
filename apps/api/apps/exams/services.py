from core.rls import tenant_scope
"""Exams & grades. Scores are numeric(6,2), never above max (DB trigger + here). 'absent_from_exam' is not a zero.
Every change of a result is written to exam_result_history (append-only). Parents see results only after publish."""
from decimal import Decimal, InvalidOperation
from django.db import transaction
from core.audit import audit
from core.responses import ApiError
from apps.students.services import rows, one, ex, ser, can, need, NF

def E(status, code, msg): return ApiError(status, code, msg)
def A(user, action, entity, eid, **kw): audit(action, entity, eid, actor_user_id=user.user_id, actor_role=user.ctx_role, tenant_id=user.ctx_tenant, **kw)
def dec(v, name="الدرجة"):
    try: d = Decimal(str(v))
    except (InvalidOperation, ValueError): raise E(400, "VALIDATION_ERROR", f"{name} غير صحيحة")
    if not d.is_finite(): raise E(400, "VALIDATION_ERROR", f"{name} غير صحيحة")
    if d != d.quantize(Decimal("0.01")): raise E(400, "VALIDATION_ERROR", f"{name}: خانتان عشريتان كحد أقصى")
    return d
def num(d): return None if d is None else float(d)

EXAM_COLS = "e.id,e.group_id,g.name AS group_name,e.subject_id,s.name AS subject_name,e.title,e.exam_date,e.max_score,e.pass_score,e.description,e.show_rank,e.published_at"
EXAM_FROM = "FROM exams e JOIN groups g ON g.tenant_id=e.tenant_id AND g.id=e.group_id LEFT JOIN subjects s ON s.tenant_id=e.tenant_id AND s.id=e.subject_id"
def _exam(t, eid):
    r = one(f"SELECT {EXAM_COLS} {EXAM_FROM} WHERE e.tenant_id=%s AND e.id=%s", [t, eid])
    if not r: raise NF()
    return r
def shape(r):
    r = dict(r); r["max_score"] = num(r["max_score"]); r["pass_score"] = num(r["pass_score"]); r["published"] = r.pop("published_at") is not None; return ser(r)

def create_exam(user, d, ip=None):
    t = user.ctx_tenant
    g = one("SELECT subject_id FROM groups WHERE tenant_id=%s AND id=%s", [t, d["group_id"]])
    if not g: raise E(400, "VALIDATION_ERROR", "المجموعة غير موجودة")
    mx = dec(d["max_score"], "الدرجة النهائية"); ps = dec(d["pass_score"], "حد النجاح") if d.get("pass_score") is not None else None
    if mx <= 0: raise E(400, "VALIDATION_ERROR", "الدرجة النهائية يجب أن تكون أكبر من صفر")
    if ps is not None and (ps < 0 or ps > mx): raise E(400, "VALIDATION_ERROR", "حد النجاح يجب ألا يتجاوز الدرجة النهائية")
    sub = d.get("subject_id") or g["subject_id"]
    if sub and not one("SELECT 1 FROM subjects WHERE tenant_id=%s AND id=%s", [t, sub]): raise E(400, "VALIDATION_ERROR", "المادة غير موجودة")
    with transaction.atomic():
        r = one("INSERT INTO exams(tenant_id,group_id,subject_id,title,exam_date,max_score,pass_score,description,show_rank,created_by) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id",
                [t, d["group_id"], sub, d["title"].strip(), d["exam_date"], mx, ps, d.get("description") or None, bool(d.get("show_rank")), user.user_id])
        A(user, "exam.create", "exam", str(r["id"]), ip=ip)
    return shape(_exam(t, r["id"]))

def update_exam(user, eid, d, ip=None):
    t = user.ctx_tenant; cur = _exam(t, eid); has = one("SELECT 1 FROM exam_results WHERE tenant_id=%s AND exam_id=%s LIMIT 1", [t, eid])
    mx = dec(d["max_score"], "الدرجة النهائية") if "max_score" in d else cur["max_score"]
    if "max_score" in d and mx != cur["max_score"] and has: raise E(409, "HAS_RESULTS", "لا يمكن تغيير الدرجة النهائية بعد إدخال درجات")
    ps = (dec(d["pass_score"], "حد النجاح") if d["pass_score"] is not None else None) if "pass_score" in d else cur["pass_score"]
    if mx <= 0 or (ps is not None and (ps < 0 or ps > mx)): raise E(400, "VALIDATION_ERROR", "الدرجة النهائية أو حد النجاح غير صحيح")
    with transaction.atomic():
        ex("UPDATE exams SET title=%s,exam_date=%s,max_score=%s,pass_score=%s,description=%s,show_rank=%s WHERE tenant_id=%s AND id=%s",
           [d.get("title", cur["title"]), d.get("exam_date", cur["exam_date"]), mx, ps, d.get("description", cur["description"]), d.get("show_rank", cur["show_rank"]), t, eid])
        A(user, "exam.update", "exam", str(eid), ip=ip)
    return shape(_exam(t, eid))

def list_exams(user, group_id=None):
    if user.ctx_role != "teacher": need(user, "grades.view")
    sql, p = f"SELECT {EXAM_COLS},(SELECT count(*) FROM exam_results r WHERE r.exam_id=e.id) AS results_count {EXAM_FROM} WHERE e.tenant_id=%s", [user.ctx_tenant]
    if group_id: sql += " AND e.group_id=%s"; p.append(group_id)
    return [shape(r) for r in rows(sql + " ORDER BY e.exam_date DESC, e.title", p)]

def _stats(exam, results):
    sc = [r["score"] for r in results if r["status"] == "scored"]
    out = {"entered": len(results), "scored": len(sc), "absent": len(results) - len(sc), "average": None, "highest": None, "lowest": None, "pass_rate": None}
    if sc:
        out.update(average=round(float(sum(sc) / len(sc)), 2), highest=float(max(sc)), lowest=float(min(sc)))
        if exam["pass_score"] is not None: out["pass_rate"] = round(100 * sum(1 for x in sc if x >= exam["pass_score"]) / len(sc), 1)
    return out
def _ranks(results):
    """Standard competition ranking among scored students (ties share a rank). Absent students get no rank."""
    sc = sorted({r["score"] for r in results if r["status"] == "scored"}, reverse=True)
    return {r["student_id"]: 1 + sum(1 for x in [y["score"] for y in results if y["status"] == "scored"] if x > r["score"]) for r in results if r["status"] == "scored"}

def get_exam(user, eid):
    """Teacher/secretary(grades.view): every enrolled student with their result, plus group statistics and ranks."""
    if user.ctx_role != "teacher": need(user, "grades.view")
    t = user.ctx_tenant; e = _exam(t, eid)
    st = rows("""SELECT s.id AS student_id,s.full_name,s.code,r.status,r.score FROM students s
                 LEFT JOIN exam_results r ON r.tenant_id=s.tenant_id AND r.student_id=s.id AND r.exam_id=%s
                 WHERE s.tenant_id=%s AND (r.id IS NOT NULL OR EXISTS (SELECT 1 FROM group_enrollments ge WHERE ge.tenant_id=s.tenant_id AND ge.student_id=s.id AND ge.group_id=%s AND ge.ends_on IS NULL))
                 ORDER BY s.full_name""", [eid, t, e["group_id"]])
    done = [r for r in st if r["status"]]; rk = _ranks(done)
    for r in st: r["rank"] = rk.get(r["student_id"]); r["score"] = num(r["score"])
    stats = _stats(e, done)
    return {"exam": shape(e), "students": [ser(r) for r in st], "stats": stats}

def save_results(user, eid, items, ip=None):
    """Upsert in one transaction. Invalid row -> nothing saved. Only real changes are written to history."""
    t = user.ctx_tenant; e = _exam(t, eid)
    if not items: raise E(400, "VALIDATION_ERROR", "لا توجد درجات")
    seen = set(); clean = []
    for it in items:
        sid = str(it["student_id"])
        if sid in seen: raise E(400, "VALIDATION_ERROR", "طالب مكرر في نفس الطلب")
        seen.add(sid); stt = it.get("status", "scored")
        if stt not in ("scored", "absent_from_exam"): raise E(400, "VALIDATION_ERROR", "حالة غير صحيحة")
        if stt == "absent_from_exam":
            if it.get("score") not in (None, ""): raise E(400, "VALIDATION_ERROR", "الغائب عن الامتحان لا تُسجَّل له درجة")
            sc = None
        else:
            if it.get("score") in (None, ""): raise E(400, "VALIDATION_ERROR", "الدرجة مطلوبة")
            sc = dec(it["score"])
            if sc < 0: raise E(400, "VALIDATION_ERROR", "الدرجة لا يمكن أن تكون سالبة")
            if sc > e["max_score"]: raise E(400, "SCORE_ABOVE_MAX", f"الدرجة أكبر من الدرجة النهائية ({e['max_score']})")
        clean.append((sid, stt, sc))
    changed = 0
    with transaction.atomic():
        for sid, stt, sc in clean:
            if not one("SELECT 1 FROM students WHERE tenant_id=%s AND id=%s", [t, sid]): raise E(400, "VALIDATION_ERROR", "طالب غير موجود")
            old = one("SELECT id,status,score FROM exam_results WHERE exam_id=%s AND student_id=%s FOR UPDATE", [eid, sid])
            if not old:
                if not one("SELECT 1 FROM group_enrollments WHERE tenant_id=%s AND group_id=%s AND student_id=%s AND ends_on IS NULL", [t, e["group_id"], sid]):
                    raise E(400, "NOT_IN_GROUP", "الطالب ليس في مجموعة الامتحان")
                r = one("INSERT INTO exam_results(tenant_id,exam_id,student_id,status,score,entered_by) VALUES (%s,%s,%s,%s,%s,%s) RETURNING id", [t, eid, sid, stt, sc, user.user_id])
                ex("INSERT INTO exam_result_history(tenant_id,result_id,old_status,old_score,new_status,new_score,changed_by,changed_at) VALUES (%s,%s,NULL,NULL,%s,%s,%s,clock_timestamp())", [t, r["id"], stt, sc, user.user_id]); changed += 1
            elif old["status"] != stt or old["score"] != sc:
                ex("UPDATE exam_results SET status=%s,score=%s,entered_by=%s,updated_at=now() WHERE id=%s", [stt, sc, user.user_id, old["id"]])
                ex("INSERT INTO exam_result_history(tenant_id,result_id,old_status,old_score,new_status,new_score,changed_by,changed_at) VALUES (%s,%s,%s,%s,%s,%s,%s,clock_timestamp())", [t, old["id"], old["status"], old["score"], stt, sc, user.user_id]); changed += 1
        if changed: A(user, "exam.results.save", "exam", str(eid), ip=ip, after={"changed": changed, "published": e["published_at"] is not None})
    return {"changed": changed, "unchanged": len(clean) - changed}

def result_history(user, eid, student_id):
    if user.ctx_role != "teacher": need(user, "grades.view")
    _exam(user.ctx_tenant, eid)
    return [ser({**r, "old_score": num(r["old_score"]), "new_score": num(r["new_score"])}) for r in rows("""SELECT h.old_status,h.old_score,h.new_status,h.new_score,u.full_name AS changed_by,h.changed_at
        FROM exam_result_history h JOIN exam_results r ON r.tenant_id=h.tenant_id AND r.id=h.result_id JOIN users u ON u.id=h.changed_by
        WHERE h.tenant_id=%s AND r.exam_id=%s AND r.student_id=%s ORDER BY h.changed_at,h.id""", [user.ctx_tenant, eid, student_id])]

def publish(user, eid, publish=True, ip=None):
    t = user.ctx_tenant; e = _exam(t, eid)
    if publish:
        if not one("SELECT 1 FROM exam_results WHERE tenant_id=%s AND exam_id=%s LIMIT 1", [t, eid]): raise E(409, "NO_RESULTS", "لا توجد درجات لنشرها")
        ex("UPDATE exams SET published_at=COALESCE(published_at,now()),published_by=COALESCE(published_by,%s) WHERE tenant_id=%s AND id=%s", [user.user_id, t, eid])
    else: ex("UPDATE exams SET published_at=NULL,published_by=NULL WHERE tenant_id=%s AND id=%s", [t, eid])
    A(user, "exam.publish" if publish else "exam.unpublish", "exam", str(eid), ip=ip)
    return shape(_exam(t, eid))

def student_progress(user, student_id):
    """Chronological scores of one student with percentage, for staff (teacher / grades.view)."""
    if user.ctx_role != "teacher": need(user, "grades.view")
    t = user.ctx_tenant
    if not one("SELECT 1 FROM students WHERE tenant_id=%s AND id=%s", [t, student_id]): raise NF()
    return _progress(t, student_id, published_only=False)

def _progress(t, sid, published_only):
    rs = rows(f"""SELECT e.id AS exam_id,e.title,e.exam_date,e.max_score,e.pass_score,e.show_rank,s.name AS subject_name,g.name AS group_name,r.status,r.score
        FROM exam_results r JOIN exams e ON e.tenant_id=r.tenant_id AND e.id=r.exam_id JOIN groups g ON g.tenant_id=e.tenant_id AND g.id=e.group_id
        LEFT JOIN subjects s ON s.tenant_id=e.tenant_id AND s.id=e.subject_id
        WHERE r.tenant_id=%s AND r.student_id=%s {'AND e.published_at IS NOT NULL' if published_only else ''} ORDER BY e.exam_date,e.title""", [t, sid])
    out = []
    for r in rs:
        others = rows("SELECT status,score FROM exam_results WHERE exam_id=%s", [r["exam_id"]])
        o = {"exam_id": r["exam_id"], "title": r["title"], "exam_date": r["exam_date"], "subject_name": r["subject_name"], "group_name": r["group_name"], "status": r["status"],
             "score": num(r["score"]), "max_score": num(r["max_score"]), "pass_score": num(r["pass_score"]),
             "percentage": round(float(r["score"] / r["max_score"] * 100), 1) if r["score"] is not None else None,
             "passed": (r["score"] >= r["pass_score"]) if (r["score"] is not None and r["pass_score"] is not None) else None}
        if r["status"] == "scored":
            sc = [x["score"] for x in others if x["status"] == "scored"]; o["group_average"] = round(float(sum(sc) / len(sc)), 2)
            if not published_only or r["show_rank"]: o["rank"] = 1 + sum(1 for x in sc if x > r["score"]); o["of"] = len(sc)
        out.append(ser(o))
    return out

def _parent_exams(user, student_id):
    if not one("SELECT 1 FROM parent_student_links WHERE parent_user_id=%s AND student_id=%s AND status='verified'", [user.user_id, student_id]): raise NF()
    t = one("SELECT tenant_id FROM students WHERE id=%s", [student_id])["tenant_id"]
    return _progress(t, student_id, published_only=True)

def parent_exams(user, student_id):
    """Verified parent link is checked first; only then is the child's tenant opened for reading (RLS tenant scope)."""
    if not one("SELECT 1 FROM parent_student_links WHERE parent_user_id=%s AND student_id=%s AND status='verified'", [user.user_id, student_id]): raise NF()
    t = one("SELECT tenant_id FROM students WHERE id=%s", [student_id])["tenant_id"]
    with tenant_scope(t): return _parent_exams(user, student_id)
