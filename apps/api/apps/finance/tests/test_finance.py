import uuid
from datetime import date
from urllib.parse import unquote
from django.db import connection
from apps.accounts.tests.helpers import *
from apps.students.tests.test_students import staff
from apps.finance import services as fs

THIS = date.today().strftime("%Y-%m")
class P5(Base):
    def setUp(self):
        super().setUp(); self.tu, self.tt = self.teacher(); self.t, _ = self.api_login("01011111111")
        self.g = data(self.t.post("groups", {"name": "ر", "stage": "ثانوي", "grade_level": "3", "monthly_fee_piasters": 20000})[1])["id"]
        self.s1 = data(self.t.post("students", {"full_name": "أحمد", "parent_phone": "01033333330", "group_id": self.g})[1])["id"]
        self.s2 = data(self.t.post("students", {"full_name": "بسمة", "parent_phone": "01033333331", "group_id": self.g})[1])["id"]
        self.t.post("finance/charges/generate", {"month": THIS})
    def dues(self, a=None, **q): return data((a or self.t).get("finance/dues?" + "&".join(f"{k}={v}" for k, v in q.items()))[1])
    def charge(self, sid): return [c for c in self.dues() if c["student_id"] == sid][0]
    def pay(self, sid, amount, cid=None, key=None, a=None, **kw):
        c = cid or self.charge(sid)["id"]; return (a or self.t).post("payments", {"student_id": sid, "method": "cash", "amount_piasters": amount, "allocations": [{"charge_id": c, "amount_piasters": amount}], "idempotency_key": str(key or uuid.uuid4()), **kw})

class Charges(P5):
    def test_generation_is_idempotent_and_uses_override(self):
        self.assertEqual(len(self.dues()), 2); self.assertEqual(data(self.t.post("finance/charges/generate", {"month": THIS})[1])["created"], 0)
        self.assertEqual(self.t.post("finance/charges/generate", {"month": "2099-01"})[0], 400)
        with connection.cursor() as c: c.execute("UPDATE group_enrollments SET monthly_fee_override_piasters=12500 WHERE student_id=%s", [self.s2])
        nxt = date.today().replace(day=1); y, m = (nxt.year - (nxt.month == 1), 12 if nxt.month == 1 else nxt.month - 1); prev = f"{y}-{m:02d}"
        with connection.cursor() as c: c.execute("UPDATE group_enrollments SET starts_on = '2020-01-01'")
        self.assertEqual(data(self.t.post("finance/charges/generate", {"month": prev})[1])["created"], 2)
        self.assertEqual({c["amount_piasters"] for c in self.dues(month=prev)}, {20000, 12500})
        self.assertTrue(all(c["status"] == "overdue" for c in self.dues(month=prev)))                 # past month, unpaid
    def test_unpaid_status_this_month_and_secretary_cannot_generate(self):
        self.assertTrue(all(c["status"] == "unpaid" and c["remaining_piasters"] == 20000 for c in self.dues()))
        sec = staff(self.t); self.assertEqual(sec.post("finance/charges/generate", {"month": THIS})[0], 403); self.assertEqual(len(self.dues(sec)), 2)

class Payments(P5):
    def test_partial_then_full_with_receipts_gapfree(self):
        s, j = self.pay(self.s1, 5000); self.assertEqual(s, 201, j); self.assertEqual(data(j)["receipt_no"], 1); self.assertEqual(self.charge(self.s1)["status"], "partial")
        self.assertEqual(self.charge(self.s1)["remaining_piasters"], 15000)
        s, j = self.pay(self.s1, 15000); self.assertEqual(data(j)["receipt_no"], 2); self.assertEqual(self.charge(self.s1)["status"], "paid")
        self.assertEqual(self.pay(self.s1, 1)[1]["error"]["code"], "OVERPAYMENT")
        r = data(self.t.get("receipts/2")[1]); self.assertEqual((r["amount_piasters"], r["student_name"], r["teacher_name"]), (15000, "أحمد", "أ. محمد")); self.assertEqual(self.t.get("receipts/99")[0], 404)
    def test_resubmit_same_key_does_not_double_charge(self):
        k = uuid.uuid4(); a = self.pay(self.s1, 5000, key=k); b = self.pay(self.s1, 5000, key=k)
        self.assertEqual((a[0], b[0]), (201, 200)); self.assertTrue(data(b[1])["replayed"]); self.assertEqual(data(a[1])["id"], data(b[1])["id"])
        self.assertEqual(self.charge(self.s1)["paid_piasters"], 5000); self.assertEqual(len(data(self.t.get("payments")[1])), 1)
        self.assertEqual(self.pay(self.s1, 6000, key=k)[1]["error"]["code"], "IDEMPOTENCY_CONFLICT")        # same key, different content
        r = self.t.c.post(API + "payments", json.dumps({"student_id": self.s1, "method": "cash", "amount_piasters": 100, "allocations": [{"charge_id": self.charge(self.s1)["id"], "amount_piasters": 100}]}), content_type="application/json", **self.t._h())
        self.assertEqual(r.json()["error"]["code"], "IDEMPOTENCY_KEY_REQUIRED")
    def test_header_key_works(self):
        k = str(uuid.uuid4()); body = {"student_id": self.s1, "method": "cash", "amount_piasters": 700, "allocations": [{"charge_id": self.charge(self.s1)["id"], "amount_piasters": 700}]}
        h = dict(self.t._h(), HTTP_IDEMPOTENCY_KEY=k)
        r1 = self.t.c.post(API + "payments", json.dumps(body), content_type="application/json", **h); r2 = self.t.c.post(API + "payments", json.dumps(body), content_type="application/json", **h)
        self.assertEqual((r1.status_code, r2.status_code), (201, 200))
    def test_validation_rules(self):
        c = self.charge(self.s1)["id"]
        for bad in (0, -5):
            self.assertEqual(self.pay(self.s1, bad)[0], 400)
        s, j = self.t.post("payments", {"student_id": self.s1, "method": "cash", "amount_piasters": 5000, "allocations": [{"charge_id": c, "amount_piasters": 4000}], "idempotency_key": str(uuid.uuid4())}); self.assertEqual(err(j), "ALLOCATION_MISMATCH")
        self.assertEqual(self.pay(self.s1, 100, cid=self.charge(self.s2)["id"])[0], 404)      # charge belongs to another student
        s, j = self.t.post("payments", {"student_id": self.s1, "method": "bitcoin", "amount_piasters": 100, "allocations": [{"charge_id": c, "amount_piasters": 100}], "idempotency_key": str(uuid.uuid4())}); self.assertEqual(s, 400)
    def test_secretary_collects_but_cannot_delete_reverse_or_adjust(self):
        sec = staff(self.t); s, j = self.pay(self.s1, 3000, a=sec); self.assertEqual(s, 201); pid = data(j)["id"]; self.assertEqual(data(j)["received_by_name"], "منى")
        self.assertEqual(sec.post("finance/adjustments", {"kind": "reversal", "payment_id": pid, "reason": "خطأ"})[0], 403)
        self.assertEqual(sec.post("finance/adjustments", {"kind": "write_off", "charge_id": self.charge(self.s1)["id"], "amount_piasters": 100, "reason": "سبب"})[0], 403)
        self.assertEqual(sec.post("finance/adjustments", {"kind": "discount", "charge_id": self.charge(self.s1)["id"], "amount_piasters": 100, "reason": "سبب"})[0], 403)   # needs discounts.apply
        self.assertEqual(sec.delete(f"payments/{pid}")[0], 405)
    def test_database_refuses_edit_or_delete_of_money_rows(self):
        self.pay(self.s1, 1000)
        for sql in ("UPDATE payment_transactions SET amount_piasters=1", "DELETE FROM payment_transactions", "UPDATE receipts SET receipt_no=9", "DELETE FROM payment_allocations", "UPDATE payment_allocations SET amount_piasters=1"):
            with self.assertRaises(Exception, msg=sql):
                with connection.cursor() as c: c.execute("SAVEPOINT x"); 
                with connection.cursor() as c:
                    try: c.execute(sql)
                    finally: c.execute("ROLLBACK TO SAVEPOINT x")
    def test_cross_tenant_isolation(self):
        pid = data(self.pay(self.s1, 1000)[1])["id"]; self.teacher("01022222222", "آخر"); b, _ = self.api_login("01022222222")
        self.assertEqual(b.get(f"payments/{pid}")[0], 404); self.assertEqual(b.get("receipts/1")[0], 404); self.assertEqual(data(b.get("finance/dues")[1]), [])
        self.assertEqual(b.post("finance/adjustments", {"kind": "reversal", "payment_id": pid, "reason": "تخريب"})[0], 404)
        self.assertEqual(self.pay(self.s1, 100, cid=self.charge(self.s1)["id"], a=b)[0], 404)
    def test_receipt_numbers_are_per_tenant(self):
        self.pay(self.s1, 1000); self.teacher("01022222222", "آخر"); b, _ = self.api_login("01022222222")
        gb = data(b.post("groups", {"name": "x", "stage": "a", "grade_level": "b", "monthly_fee_piasters": 5000})[1])["id"]; sb = data(b.post("students", {"full_name": "ز", "parent_phone": "01077777777", "group_id": gb})[1])["id"]
        b.post("finance/charges/generate", {"month": THIS}); c = data(b.get("finance/dues")[1])[0]["id"]; self.assertEqual(data(self.pay(sb, 100, cid=c, a=b)[1])["receipt_no"], 1)

class Adjustments(P5):
    def test_reversal_restores_balance_once_and_keeps_original(self):
        pid = data(self.pay(self.s1, 8000)[1])["id"]; c = self.charge(self.s1); self.assertEqual(c["remaining_piasters"], 12000)
        self.assertEqual(self.t.post("finance/adjustments", {"kind": "reversal", "payment_id": pid, "reason": ""})[0], 400)
        self.assertEqual(self.t.post("finance/adjustments", {"kind": "reversal", "payment_id": pid, "reason": "تحصيل بالخطأ"})[0], 201)
        self.assertEqual(self.charge(self.s1)["remaining_piasters"], 20000); self.assertTrue(data(self.t.get(f"payments/{pid}")[1])["reversed"])
        self.assertEqual(self.t.post("finance/adjustments", {"kind": "reversal", "payment_id": pid, "reason": "مرة ثانية"})[1]["error"]["code"], "ALREADY_REVERSED")
        self.assertEqual(self.t.get("finance/reports/daily")[1]["data"]["total_piasters"], 0)           # reversed money is not "collected"
        self.assertEqual(self.pay(self.s1, 20000)[0], 201)                                               # can pay again in full
    def test_discount_writeoff_correction_rules(self):
        c = self.charge(self.s1)["id"]; adj = lambda k, a, r="سبب": self.t.post("finance/adjustments", {"kind": k, "charge_id": c, "amount_piasters": a, "reason": r})
        self.assertEqual(adj("discount", 5000)[0], 201); self.assertEqual(self.charge(self.s1)["due_piasters"], 15000)
        self.assertEqual(adj("discount", -1)[0], 400); self.assertEqual(adj("discount", 5000, "")[0], 400)
        self.assertEqual(adj("discount", 99999)[1]["error"]["code"], "EXCEEDS_REMAINING")
        self.assertEqual(adj("correction", 1000)[0], 201); self.assertEqual(self.charge(self.s1)["due_piasters"], 16000)
        self.pay(self.s1, 16000); self.assertEqual(self.charge(self.s1)["status"], "paid"); self.assertEqual(adj("correction", -500)[1]["error"]["code"], "EXCEEDS_REMAINING")
        with connection.cursor() as cur: cur.execute("SELECT count(*) FROM financial_adjustments"); self.assertEqual(cur.fetchone()[0], 2)
    def test_secretary_with_discounts_permission_may_discount_only(self):
        sec = staff(self.t, perms=("discounts.apply",)); c = self.charge(self.s1)["id"]
        self.assertEqual(sec.post("finance/adjustments", {"kind": "discount", "charge_id": c, "amount_piasters": 1000, "reason": "خصم أخوة"})[0], 201)
        self.assertEqual(sec.post("finance/adjustments", {"kind": "write_off", "charge_id": c, "amount_piasters": 1000, "reason": "سبب"})[0], 403)
    def test_audit_trail_of_money_actions(self):
        pid = data(self.pay(self.s1, 1000)[1])["id"]; self.t.post("finance/adjustments", {"kind": "reversal", "payment_id": pid, "reason": "خطأ"})
        with connection.cursor() as c: c.execute("SELECT action FROM audit_logs WHERE action LIKE 'payment.%%' ORDER BY id"); self.assertEqual([r[0] for r in c.fetchall()], ["payment.create", "payment.reverse"])

class Booklets(P5):
    def test_payment_and_delivery_are_separate_and_stock_tracked(self):
        s, j = self.t.post("booklets", {"title": "مذكرة 1", "price_piasters": 6000, "stock_qty": 1}); self.assertEqual(s, 201); b = data(j)["id"]
        s, j = self.t.post(f"booklets/{b}/orders", {"student_id": self.s1}); self.assertEqual(s, 201); oid = data(j)["id"]
        self.assertEqual(self.t.post(f"booklets/{b}/orders", {"student_id": self.s1})[1]["error"]["code"], "ALREADY_ORDERED")
        self.assertEqual(self.t.post(f"booklets/{b}/orders", {"student_id": self.s2})[1]["error"]["code"], "OUT_OF_STOCK")
        o = lambda: data(self.t.get(f"students/{self.s1}/booklet-orders")[1])[0]; self.assertEqual((o()["payment_status"], o()["delivery_status"]), ("unpaid", "not_delivered"))
        s, j = self.t.post("payments", {"student_id": self.s1, "method": "cash", "amount_piasters": 6000, "allocations": [{"booklet_order_id": oid, "amount_piasters": 6000}], "idempotency_key": str(uuid.uuid4())}); self.assertEqual(s, 201, j)
        self.assertEqual((o()["payment_status"], o()["delivery_status"]), ("paid", "not_delivered"))       # paid, not yet received
        self.assertEqual(data(self.t.post(f"booklet-orders/{oid}/delivery", {"delivered": True})[1])["delivery_status"], "delivered")
        sec = staff(self.t); self.assertEqual(sec.post("booklets", {"title": "x", "price_piasters": 1})[0], 403)    # price needs prices.edit

class Reports(P5):
    def test_daily_monthly_by_secretary_and_group_and_overdue(self):
        sec = staff(self.t); self.pay(self.s1, 5000, a=sec); self.pay(self.s2, 20000)
        d = data(self.t.get("finance/reports/daily")[1]); self.assertEqual((d["total_piasters"], d["payments"]), (25000, 2)); self.assertEqual({x["secretary"]: x["total"] for x in d["by_secretary"]}, {"منى": 5000, "أ. محمد": 20000})
        self.assertEqual(d["by_group"][0]["total"], 25000); self.assertEqual(data(self.t.get(f"finance/reports/monthly?month={THIS}")[1])["total_piasters"], 25000)
        self.assertEqual(sec.get("finance/reports/daily")[0], 403)                                          # needs reports.view
        ov = data(self.t.get("finance/reports/overdue")[1]); self.assertEqual(ov["count"], 0)
        with connection.cursor() as c: c.execute("UPDATE student_charges SET period_month = (date_trunc('month', current_date) - interval '2 months')::date WHERE student_id=%s", [self.s1])
        ov = data(self.t.get("finance/reports/overdue")[1]); self.assertEqual((ov["count"], ov["total_remaining_piasters"]), (1, 15000))
        rv = staff(self.t, "ر", "01055555555", ["reports.view"]); self.assertEqual(rv.get("finance/reports/daily")[0], 200)

class ParentView(P5):
    def test_parent_sees_only_own_child_finance(self):
        self.pay(self.s1, 5000); tok = self.token_from_url(unquote(data(self.t.post(f"students/{self.s1}/parent-invites")[1])["delivery"]["wa_link"]))
        p = Api(); p.post("auth/accept-invite", {"token": tok, "password": PW}); d = data(p.get(f"parent/children/{self.s1}/finance")[1])
        self.assertEqual((d["total_remaining_piasters"], len(d["payments"]), d["charges"][0]["status"]), (15000, 1, "partial"))
        self.assertNotIn("received_by_name", d["payments"][0]); self.assertEqual(p.get(f"parent/children/{self.s2}/finance")[0], 404)
        for path in ("finance/dues", "payments", "finance/reports/daily"): self.assertEqual(p.get(path)[0], 403, path)
