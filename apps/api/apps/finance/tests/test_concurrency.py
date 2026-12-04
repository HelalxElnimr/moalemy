import threading, uuid
from datetime import date
from django.db import connection, connections
from django.test import TransactionTestCase
from django.core.cache import cache
from apps.accounts import services as svc
from apps.accounts.tests.helpers import Api, PW, data
from apps.students.models import Student

class Race(TransactionTestCase):
    """Real parallel requests on separate DB connections (no wrapping transaction)."""
    def setUp(self):
        cache.clear(); u, t = svc.register_teacher("أ", "01011111111", PW); a = Api(); a.login("01011111111"); self.a = a
        self.g = data(a.post("groups", {"name": "g", "stage": "a", "grade_level": "b", "monthly_fee_piasters": 10000})[1])["id"]
        self.s = data(a.post("students", {"full_name": "x", "parent_phone": "01033333330", "group_id": self.g})[1])["id"]
        a.post("finance/charges/generate", {"month": date.today().strftime("%Y-%m")}); self.c = data(a.get("finance/dues")[1])[0]["id"]
    def tearDown(self):   # triggers forbid DELETE on money tables, so truncate everything (unmanaged tables are not flushed by Django)
        with connection.cursor() as c:
            c.execute("SELECT string_agg(quote_ident(tablename), ',') FROM pg_tables WHERE schemaname='public' AND tablename NOT LIKE 'django_%%' AND tablename NOT LIKE 'auth_group%%' AND tablename NOT LIKE 'auth_perm%%' AND tablename NOT LIKE 'auth_user%%'")
            c.execute("TRUNCATE " + c.fetchone()[0] + " CASCADE") if False else None
            c.execute("SELECT tablename FROM pg_tables WHERE schemaname='public'"); names = [r[0] for r in c.fetchall() if not r[0].startswith(('django_', 'auth_group', 'auth_permission', 'auth_user'))]
            c.execute("TRUNCATE " + ",".join(names) + " RESTART IDENTITY CASCADE")
    def fire(self, bodies):
        out = []; 
        def go(b):
            try:
                from django.test import Client; import json
                cl = Client(); cl.cookies = self.a.c.cookies
                r = cl.post("/api/v1/payments", json.dumps(b), content_type="application/json", HTTP_X_CSRF_TOKEN=self.a.csrf); out.append((r.status_code, r.json()))
            finally: connections.close_all()
        ts = [threading.Thread(target=go, args=(b,)) for b in bodies]; [t.start() for t in ts]; [t.join() for t in ts]; return out
    def body(self, amount, key): return {"student_id": self.s, "method": "cash", "amount_piasters": amount, "allocations": [{"charge_id": self.c, "amount_piasters": amount}], "idempotency_key": str(key)}
    def test_same_key_sent_five_times_in_parallel_collects_once(self):
        k = uuid.uuid4(); out = self.fire([self.body(4000, k)] * 5)
        self.assertTrue(all(s in (200, 201) for s, _ in out), out); self.assertEqual(len({j["data"]["id"] for _, j in out}), 1)
        with connection.cursor() as c: c.execute("SELECT count(*), COALESCE(sum(amount_piasters),0) FROM payment_transactions"); self.assertEqual(c.fetchone(), (1, 4000))
    def test_two_cashiers_cannot_overcollect_one_charge(self):
        out = self.fire([self.body(7000, uuid.uuid4()), self.body(7000, uuid.uuid4())])
        self.assertEqual(sorted(s for s, _ in out), [201, 409], out)
        with connection.cursor() as c: c.execute("SELECT COALESCE(sum(amount_piasters),0) FROM payment_allocations"); self.assertEqual(c.fetchone()[0], 7000)
        with connection.cursor() as c: c.execute("SELECT array_agg(receipt_no) FROM receipts"); self.assertEqual(c.fetchone()[0], [1])
