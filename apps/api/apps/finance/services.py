from core.rls import tenant_scope
"""Money rules: integer piasters only. Payments, allocations, receipts and adjustments are append-only (DB triggers).
Remaining = charge + corrections - discounts/write-offs - allocations of payments that were not reversed."""
import uuid as _uuid
from datetime import date, timedelta
from django.db import IntegrityError, transaction
from core.audit import audit
from core.responses import ApiError
from apps.students.services import rows, one, ex, ser, can, need, NF, get_student

def E(status, code, msg): return ApiError(status, code, msg)
def A(user, action, entity, eid, **kw): audit(action, entity, eid, actor_user_id=user.user_id, actor_role=user.ctx_role, tenant_id=user.ctx_tenant, **kw)
def month_start(d): return date(d.year, d.month, 1)
def next_month(d): return date(d.year + (d.month == 12), d.month % 12 + 1, 1)
def parse_month(m):
    try: y, mo = str(m)[:7].split("-"); return date(int(y), int(mo), 1)
    except Exception: raise E(400, "VALIDATION_ERROR", "الشهر غير صحيح (YYYY-MM)")
def today_cairo():
    from datetime import datetime; from zoneinfo import ZoneInfo; return datetime.now(ZoneInfo("Africa/Cairo")).date()

NOT_REVERSED = "NOT EXISTS (SELECT 1 FROM financial_adjustments r WHERE r.tenant_id=pa.tenant_id AND r.payment_id=pa.payment_id AND r.kind='reversal')"
CHARGES_SQL = f"""
SELECT c.id,c.student_id,s.full_name AS student_name,s.code AS student_code,c.group_id,g.name AS group_name,c.period_month,c.kind,c.amount_piasters,
       COALESCE(adj.d,0) AS adjustments_piasters, c.amount_piasters+COALESCE(adj.d,0) AS due_piasters, COALESCE(a.paid,0) AS paid_piasters,
       c.amount_piasters+COALESCE(adj.d,0)-COALESCE(a.paid,0) AS remaining_piasters
FROM student_charges c JOIN students s ON s.tenant_id=c.tenant_id AND s.id=c.student_id LEFT JOIN groups g ON g.tenant_id=c.tenant_id AND g.id=c.group_id
LEFT JOIN (SELECT pa.charge_id, sum(pa.amount_piasters) AS paid FROM payment_allocations pa WHERE pa.tenant_id=%(t)s AND pa.charge_id IS NOT NULL AND {NOT_REVERSED} GROUP BY 1) a ON a.charge_id=c.id
LEFT JOIN (SELECT charge_id, sum(CASE WHEN kind IN ('discount','write_off') THEN -amount_piasters ELSE amount_piasters END) AS d FROM financial_adjustments WHERE tenant_id=%(t)s AND charge_id IS NOT NULL AND kind IN ('discount','write_off','correction') GROUP BY 1) adj ON adj.charge_id=c.id
WHERE c.tenant_id=%(t)s"""

def status_of(r, today=None):
    today = today or today_cairo()
    if r["remaining_piasters"] <= 0: return "paid"
    if next_month(r["period_month"]) <= today: return "overdue"          # assumption: due by end of its month
    return "partial" if r["paid_piasters"] > 0 else "unpaid"
def shape(r):
    r = dict(r); r["status"] = status_of(r); return ser(r)

def charges(user, month=None, group_id=None, status=None, student_id=None, lock=False):
    sql, p = CHARGES_SQL, {"t": user.ctx_tenant}
    if month: sql += " AND c.period_month=%(m)s"; p["m"] = parse_month(month)
    if group_id: sql += " AND c.group_id=%(g)s"; p["g"] = group_id
    if student_id: sql += " AND c.student_id=%(s)s"; p["s"] = student_id
    out = [shape(r) for r in rows(sql + " ORDER BY c.period_month DESC, s.full_name", p)]
    return [r for r in out if not status or r["status"] == status]

def generate_charges(user, month, group_id=None, ip=None):
    m = parse_month(month); nm = next_month(m)
    if m > month_start(today_cairo()): raise E(400, "VALIDATION_ERROR", "لا يمكن توليد مستحقات شهر لم يبدأ")
    p = [user.ctx_tenant, m, user.user_id, user.ctx_tenant, nm, m]; extra = ""
    if group_id: extra = " AND e.group_id=%s"; p.append(group_id)
    n = ex(f"""INSERT INTO student_charges(tenant_id,student_id,group_id,kind,period_month,amount_piasters,created_by)
        SELECT %s,e.student_id,e.group_id,'monthly_fee',%s,COALESCE(e.monthly_fee_override_piasters,g.monthly_fee_piasters),%s
        FROM group_enrollments e JOIN groups g ON g.tenant_id=e.tenant_id AND g.id=e.group_id JOIN students s ON s.tenant_id=e.tenant_id AND s.id=e.student_id
        WHERE e.tenant_id=%s AND e.starts_on < %s AND (e.ends_on IS NULL OR e.ends_on >= %s) AND s.status='active' AND COALESCE(e.monthly_fee_override_piasters,g.monthly_fee_piasters) > 0 {extra}
        ON CONFLICT (student_id, group_id, period_month) WHERE kind='monthly_fee' DO NOTHING""", p)
    A(user, "charges.generate", "tenant", user.ctx_tenant, after={"month": str(m), "created": n}, ip=ip); return n

# ---------- payments ----------
def _receipt(user, pid):
    r = one("SELECT receipt_no FROM receipts WHERE tenant_id=%s AND payment_id=%s", [user.ctx_tenant, pid]); return r["receipt_no"]
def payment_view(user, pid):
    p = one("""SELECT p.id,p.student_id,s.full_name AS student_name,s.code AS student_code,p.amount_piasters,p.method,p.received_at,p.note,u.full_name AS received_by_name,p.received_by,rc.receipt_no,
               EXISTS (SELECT 1 FROM financial_adjustments r WHERE r.tenant_id=p.tenant_id AND r.payment_id=p.id AND r.kind='reversal') AS reversed
               FROM payment_transactions p JOIN students s ON s.tenant_id=p.tenant_id AND s.id=p.student_id JOIN users u ON u.id=p.received_by JOIN receipts rc ON rc.tenant_id=p.tenant_id AND rc.payment_id=p.id
               WHERE p.tenant_id=%s AND p.id=%s""", [user.ctx_tenant, pid])
    if not p: raise NF()
    p = ser(p); p.pop("received_by", None)
    p["allocations"] = [ser(a) for a in rows("""SELECT pa.amount_piasters,c.period_month,g.name AS group_name,b.title AS booklet_title FROM payment_allocations pa
        LEFT JOIN student_charges c ON c.tenant_id=pa.tenant_id AND c.id=pa.charge_id LEFT JOIN groups g ON g.tenant_id=c.tenant_id AND g.id=c.group_id
        LEFT JOIN student_booklet_orders o ON o.tenant_id=pa.tenant_id AND o.id=pa.booklet_order_id LEFT JOIN booklets b ON b.tenant_id=o.tenant_id AND b.id=o.booklet_id
        WHERE pa.tenant_id=%s AND pa.payment_id=%s ORDER BY c.period_month""", [user.ctx_tenant, pid])]
    return p

def create_payment(user, d, ip=None):
    key = d["idempotency_key"]; amount = d["amount_piasters"]; allocs = d["allocations"]
    if amount <= 0 or not allocs or any(a["amount_piasters"] <= 0 for a in allocs): raise E(400, "VALIDATION_ERROR", "المبالغ يجب أن تكون أكبر من صفر")
    if sum(a["amount_piasters"] for a in allocs) != amount: raise E(400, "ALLOCATION_MISMATCH", "مجموع التخصيصات لا يساوي مبلغ الدفعة")
    if len({(str(a.get("charge_id")), str(a.get("booklet_order_id"))) for a in allocs}) != len(allocs): raise E(400, "VALIDATION_ERROR", "تخصيص مكرر")
    for a in allocs:
        if bool(a.get("charge_id")) == bool(a.get("booklet_order_id")): raise E(400, "VALIDATION_ERROR", "كل تخصيص لمستحق واحد أو مذكرة واحدة")
    sig = sorted((str(a.get("charge_id") or a.get("booklet_order_id")), a["amount_piasters"]) for a in allocs)
    # idempotency: the same key + same content returns the original receipt; same key + different content is refused
    prev = one("SELECT id,student_id,amount_piasters,method FROM payment_transactions WHERE tenant_id=%s AND idempotency_key=%s", [user.ctx_tenant, key])
    def same(prev):
        old = sorted((str(r["cid"]), r["amount_piasters"]) for r in rows("SELECT COALESCE(charge_id,booklet_order_id) AS cid,amount_piasters FROM payment_allocations WHERE tenant_id=%s AND payment_id=%s", [user.ctx_tenant, prev["id"]]))
        return str(prev["student_id"]) == str(d["student_id"]) and prev["amount_piasters"] == amount and prev["method"] == d["method"] and old == sig
    if prev:
        if not same(prev): raise E(409, "IDEMPOTENCY_CONFLICT", "نفس مفتاح الطلب استُخدم لعملية مختلفة")
        v = payment_view(user, prev["id"]); v["replayed"] = True; return v
    get_student(user, d["student_id"])
    # lock the targets so two cashiers cannot over-collect the same charge
    for a in allocs:
        if a.get("charge_id"):
            if not one("SELECT 1 FROM student_charges WHERE tenant_id=%s AND id=%s AND student_id=%s FOR UPDATE", [user.ctx_tenant, a["charge_id"], d["student_id"]]): raise NF()
            cur = one(CHARGES_SQL + " AND c.id=%(c)s", {"t": user.ctx_tenant, "c": a["charge_id"]})
            if a["amount_piasters"] > cur["remaining_piasters"]: raise E(409, "OVERPAYMENT", "المبلغ أكبر من المتبقي على هذا المستحق")
        else:
            if not one("SELECT 1 FROM student_booklet_orders WHERE tenant_id=%s AND id=%s AND student_id=%s FOR UPDATE", [user.ctx_tenant, a["booklet_order_id"], d["student_id"]]): raise NF()
            if a["amount_piasters"] > booklet_remaining(user, a["booklet_order_id"]): raise E(409, "OVERPAYMENT", "المبلغ أكبر من المتبقي على هذه المذكرة")
    try:
        with transaction.atomic():
            p = one("INSERT INTO payment_transactions(tenant_id,student_id,amount_piasters,method,received_by,idempotency_key,note) VALUES (%s,%s,%s,%s,%s,%s,%s) RETURNING id",
                    [user.ctx_tenant, d["student_id"], amount, d["method"], user.user_id, key, d.get("note") or None])
            for a in allocs: ex("INSERT INTO payment_allocations(tenant_id,payment_id,charge_id,booklet_order_id,amount_piasters) VALUES (%s,%s,%s,%s,%s)", [user.ctx_tenant, p["id"], a.get("charge_id"), a.get("booklet_order_id"), a["amount_piasters"]])
            seq = one("UPDATE tenants SET receipt_seq=receipt_seq+1 WHERE id=%s RETURNING receipt_seq", [user.ctx_tenant])["receipt_seq"]      # row lock => gap-free per tenant
            ex("INSERT INTO receipts(tenant_id,payment_id,receipt_no) VALUES (%s,%s,%s)", [user.ctx_tenant, p["id"], seq])
    except IntegrityError:        # lost a race on the same idempotency key
        prev = one("SELECT id FROM payment_transactions WHERE tenant_id=%s AND idempotency_key=%s", [user.ctx_tenant, key])
        if not prev: raise
        v = payment_view(user, prev["id"]); v["replayed"] = True; return v
    A(user, "payment.create", "payment", p["id"], after={"amount_piasters": amount, "receipt_no": seq, "student_id": str(d["student_id"])}, ip=ip)
    v = payment_view(user, p["id"]); v["replayed"] = False; return v

def list_payments(user, student_id=None, day=None, limit=100):
    sql = "SELECT p.id FROM payment_transactions p WHERE p.tenant_id=%s"; p = [user.ctx_tenant]
    if student_id: sql += " AND p.student_id=%s"; p.append(student_id)
    if day: sql += " AND (p.received_at AT TIME ZONE 'Africa/Cairo')::date=%s"; p.append(day)
    return [payment_view(user, r["id"]) for r in rows(sql + " ORDER BY p.received_at DESC LIMIT %s", p + [min(int(limit), 200)])]
def receipt(user, no):
    r = one("SELECT payment_id FROM receipts WHERE tenant_id=%s AND receipt_no=%s", [user.ctx_tenant, no])
    if not r: raise NF()
    v = payment_view(user, r["payment_id"]); t = one("SELECT name FROM tenants WHERE id=%s", [user.ctx_tenant]); v["teacher_name"] = t["name"]; return v

# ---------- adjustments (teacher; discount also for secretary with discounts.apply) ----------
def adjust(user, kind, reason, payment_id=None, charge_id=None, amount=None, ip=None):
    if len((reason or "").strip()) < 3: raise E(400, "VALIDATION_ERROR", "السبب مطلوب")
    reason = reason.strip()
    if kind == "discount":
        if not can(user, "discounts.apply"): raise E(403, "FORBIDDEN", "ليس لديك صلاحية لهذا الإجراء")
    elif user.ctx_role != "teacher": raise E(403, "FORBIDDEN", "ليس لديك صلاحية لهذا الإجراء")
    if kind == "reversal":
        p = one("SELECT id,amount_piasters FROM payment_transactions WHERE tenant_id=%s AND id=%s", [user.ctx_tenant, payment_id])
        if not p: raise NF()
        if one("SELECT 1 FROM financial_adjustments WHERE tenant_id=%s AND payment_id=%s AND kind='reversal'", [user.ctx_tenant, payment_id]): raise E(409, "ALREADY_REVERSED", "تم عكس هذه الدفعة بالفعل")
        try:
            with transaction.atomic(): r = one("INSERT INTO financial_adjustments(tenant_id,kind,payment_id,amount_piasters,reason,created_by) VALUES (%s,'reversal',%s,%s,%s,%s) RETURNING id", [user.ctx_tenant, payment_id, p["amount_piasters"], reason, user.user_id])
        except IntegrityError: raise E(409, "ALREADY_REVERSED", "تم عكس هذه الدفعة بالفعل")
        A(user, "payment.reverse", "payment", payment_id, after={"reason": reason, "amount_piasters": p["amount_piasters"]}, ip=ip); return {"id": str(r["id"])}
    if kind not in ("discount", "write_off", "correction") or not charge_id or not amount: raise E(400, "VALIDATION_ERROR", "بيانات غير صحيحة")
    if kind != "correction" and amount <= 0: raise E(400, "VALIDATION_ERROR", "المبلغ يجب أن يكون موجباً")
    one("SELECT 1 FROM student_charges WHERE tenant_id=%s AND id=%s FOR UPDATE", [user.ctx_tenant, charge_id])
    c = one(CHARGES_SQL + " AND c.id=%(c)s", {"t": user.ctx_tenant, "c": charge_id})
    if not c: raise NF()
    delta = -amount if kind in ("discount", "write_off") else amount
    if c["remaining_piasters"] + delta < 0: raise E(409, "EXCEEDS_REMAINING", "التعديل أكبر من المتبقي (يلزم عكس دفعة أولاً)")
    r = one("INSERT INTO financial_adjustments(tenant_id,kind,charge_id,amount_piasters,reason,created_by) VALUES (%s,%s,%s,%s,%s,%s) RETURNING id", [user.ctx_tenant, kind, charge_id, amount, reason, user.user_id])
    A(user, f"charge.{kind}", "charge", charge_id, after={"amount_piasters": amount, "reason": reason}, ip=ip); return {"id": str(r["id"])}

# ---------- booklets (separate from monthly fees; payment and delivery are independent) ----------
def booklet_remaining(user, oid):
    r = one(f"""SELECT o.price_piasters-COALESCE((SELECT sum(pa.amount_piasters) FROM payment_allocations pa WHERE pa.tenant_id=o.tenant_id AND pa.booklet_order_id=o.id AND {NOT_REVERSED}),0) AS rem
                FROM student_booklet_orders o WHERE o.tenant_id=%s AND o.id=%s""", [user.ctx_tenant, oid]); return r["rem"]
def create_booklet(user, d, ip=None):
    if not can(user, "prices.edit"): raise E(403, "FORBIDDEN", "ليس لديك صلاحية لهذا الإجراء")
    r = one("INSERT INTO booklets(tenant_id,title,grade_level,price_piasters,stock_tracked,stock_qty) VALUES (%s,%s,%s,%s,%s,%s) RETURNING id", [user.ctx_tenant, d["title"].strip(), d.get("grade_level") or None, d["price_piasters"], d.get("stock_qty") is not None, d.get("stock_qty")])
    A(user, "booklet.create", "booklet", r["id"], after={"price_piasters": d["price_piasters"]}, ip=ip); return {"id": str(r["id"])}
def list_booklets(user): return [ser(r) for r in rows("SELECT id,title,grade_level,price_piasters,stock_tracked,stock_qty,status FROM booklets WHERE tenant_id=%s AND status='active' ORDER BY title", [user.ctx_tenant])]
def order_booklet(user, booklet_id, student_id, ip=None):
    b = one("SELECT id,price_piasters,stock_tracked,stock_qty FROM booklets WHERE tenant_id=%s AND id=%s AND status='active' FOR UPDATE", [user.ctx_tenant, booklet_id])
    if not b: raise NF()
    get_student(user, student_id)
    if one("SELECT 1 FROM student_booklet_orders WHERE tenant_id=%s AND booklet_id=%s AND student_id=%s", [user.ctx_tenant, booklet_id, student_id]): raise E(409, "ALREADY_ORDERED", "الطالب طلب هذه المذكرة بالفعل")
    if b["stock_tracked"] and (b["stock_qty"] or 0) < 1: raise E(409, "OUT_OF_STOCK", "نفدت الكمية")
    try:
        with transaction.atomic(): o = one("INSERT INTO student_booklet_orders(tenant_id,booklet_id,student_id,price_piasters,created_by) VALUES (%s,%s,%s,%s,%s) RETURNING id", [user.ctx_tenant, booklet_id, student_id, b["price_piasters"], user.user_id])
    except IntegrityError: raise E(409, "ALREADY_ORDERED", "الطالب طلب هذه المذكرة بالفعل")
    if b["stock_tracked"]: ex("UPDATE booklets SET stock_qty=stock_qty-1 WHERE tenant_id=%s AND id=%s", [user.ctx_tenant, booklet_id])
    ex("INSERT INTO booklet_deliveries(tenant_id,order_id,status) VALUES (%s,%s,'not_delivered')", [user.ctx_tenant, o["id"]])
    A(user, "booklet.order", "student", student_id, after={"booklet_id": str(booklet_id)}, ip=ip); return {"id": str(o["id"]), "price_piasters": b["price_piasters"]}
def set_delivery(user, oid, delivered, ip=None):
    if not one("SELECT 1 FROM student_booklet_orders WHERE tenant_id=%s AND id=%s", [user.ctx_tenant, oid]): raise NF()
    ex("UPDATE booklet_deliveries SET status=%s, delivered_at=CASE WHEN %s THEN now() END, delivered_by=CASE WHEN %s THEN %s::uuid END WHERE tenant_id=%s AND order_id=%s", ["delivered" if delivered else "not_delivered", delivered, delivered, str(user.user_id), user.ctx_tenant, oid])
    A(user, "booklet.delivery", "booklet_order", oid, after={"delivered": delivered}, ip=ip); return booklet_orders(user, order_id=oid)[0]
def booklet_orders(user, student_id=None, order_id=None):
    sql = f"""SELECT o.id,o.student_id,b.title,o.price_piasters,o.created_at,d.status AS delivery_status,d.delivered_at,
        COALESCE((SELECT sum(pa.amount_piasters) FROM payment_allocations pa WHERE pa.tenant_id=o.tenant_id AND pa.booklet_order_id=o.id AND {NOT_REVERSED}),0) AS paid_piasters
        FROM student_booklet_orders o JOIN booklets b ON b.tenant_id=o.tenant_id AND b.id=o.booklet_id LEFT JOIN booklet_deliveries d ON d.tenant_id=o.tenant_id AND d.order_id=o.id WHERE o.tenant_id=%s"""
    p = [user.ctx_tenant]
    if student_id: sql += " AND o.student_id=%s"; p.append(student_id)
    if order_id: sql += " AND o.id=%s"; p.append(order_id)
    out = []
    for r in rows(sql + " ORDER BY o.created_at DESC", p):
        r["remaining_piasters"] = r["price_piasters"] - r["paid_piasters"]; r["payment_status"] = "paid" if r["remaining_piasters"] <= 0 else ("partial" if r["paid_piasters"] > 0 else "unpaid"); out.append(ser(r))
    return out

# ---------- reports ----------
def _need_reports(user):
    if not can(user, "reports.view"): raise E(403, "FORBIDDEN", "ليس لديك صلاحية لهذا الإجراء")
LIVE = "NOT EXISTS (SELECT 1 FROM financial_adjustments r WHERE r.tenant_id=p.tenant_id AND r.payment_id=p.id AND r.kind='reversal')"
def report_collection(user, kind, day=None, month=None):
    _need_reports(user)
    if kind == "daily": d = day or str(today_cairo()); cond, p = "(p.received_at AT TIME ZONE 'Africa/Cairo')::date=%s", [d]
    else: m = parse_month(month or today_cairo()); cond, p = "(p.received_at AT TIME ZONE 'Africa/Cairo')::date >= %s AND (p.received_at AT TIME ZONE 'Africa/Cairo')::date < %s", [m, next_month(m)]
    base = f"FROM payment_transactions p WHERE p.tenant_id=%s AND {LIVE} AND {cond}"; bp = [user.ctx_tenant] + p
    tot = one(f"SELECT COALESCE(sum(p.amount_piasters),0) AS total, count(*) AS count {base}", bp)
    by_sec = rows(f"SELECT u.full_name AS secretary, sum(p.amount_piasters) AS total, count(*) AS count {base.replace('FROM payment_transactions p','FROM payment_transactions p JOIN users u ON u.id=p.received_by')} GROUP BY u.full_name ORDER BY 2 DESC", bp)
    by_grp = rows(f"""SELECT g.name AS group_name, sum(pa.amount_piasters) AS total FROM payment_transactions p JOIN payment_allocations pa ON pa.tenant_id=p.tenant_id AND pa.payment_id=p.id
        JOIN student_charges c ON c.tenant_id=pa.tenant_id AND c.id=pa.charge_id JOIN groups g ON g.tenant_id=c.tenant_id AND g.id=c.group_id WHERE p.tenant_id=%s AND {LIVE} AND {cond} GROUP BY g.name ORDER BY 2 DESC""", bp)
    return {"total_piasters": tot["total"], "payments": tot["count"], "by_secretary": [ser(r) for r in by_sec], "by_group": [ser(r) for r in by_grp]}
def report_overdue(user):
    _need_reports(user); out = [c for c in charges(user) if c["status"] == "overdue"]
    return {"count": len(out), "total_remaining_piasters": sum(c["remaining_piasters"] for c in out), "items": out}

# ---------- parent ----------
def _parent_finance(user, student_id):
    if not one("SELECT 1 FROM parent_student_links WHERE parent_user_id=%s AND student_id=%s AND status='verified'", [user.user_id, student_id]): raise NF()
    t = one("SELECT tenant_id FROM students WHERE id=%s", [student_id])["tenant_id"]
    class U: pass
    u = U(); u.ctx_tenant = t; u.user_id = user.user_id
    ch = charges(u, student_id=student_id)
    for c in ch: [c.pop(k, None) for k in ("student_name", "student_code")]
    pays = [payment_view(u, r["id"]) for r in rows("SELECT id FROM payment_transactions WHERE tenant_id=%s AND student_id=%s ORDER BY received_at DESC LIMIT 100", [t, student_id])]
    for p in pays: p.pop("received_by_name", None)
    return {"charges": ch, "payments": pays, "booklets": booklet_orders(u, student_id=student_id), "total_remaining_piasters": sum(c["remaining_piasters"] for c in ch if c["remaining_piasters"] > 0)}

def parent_finance(user, student_id):
    """Verified parent link is checked first; only then is the child's tenant opened for reading (RLS tenant scope)."""
    if not one("SELECT 1 FROM parent_student_links WHERE parent_user_id=%s AND student_id=%s AND status='verified'", [user.user_id, student_id]): raise NF()
    t = one("SELECT tenant_id FROM students WHERE id=%s", [student_id])["tenant_id"]
    with tenant_scope(t): return _parent_finance(user, student_id)
