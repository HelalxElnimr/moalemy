from django.db import connection, DatabaseError, transaction
from apps.accounts import services as svc
from apps.accounts.models import PlatformRoleAssignment
from core import crypto
from apps.accounts.tests.helpers import *

def tot(sec): return crypto.totp_now(sec) if hasattr(crypto, "totp_now") else crypto.totp(sec)
class P7(Base):
    def mk_admin(self, phone, perms, role="admin"):
        r = data(self.sa.post("super-admin/admins/list", {"full_name": "أدمن " + phone[-2:], "phone": phone, "password": PW, "role": role, "permissions": perms})[1])
        a = Api(); s, j = a.login(phone, totp_code=tot(r["totp_provisioning_uri"].split("secret=")[1].split("&")[0])); assert s == 200, j; return a, r["user_id"]
    def setUp(self):
        super().setUp(); boot = svc._new_user("boot", "+201000000001", PW); PlatformRoleAssignment.objects.create(user=boot, role="super_admin", granted_by=boot)
        u, uri = svc.create_admin(boot.id, "سوبر", "01077777777", PW, "super_admin"); self.sa_id = str(u.id); self.sa = Api(); self.sa.login("01077777777", totp_code=tot(uri.split("secret=")[1].split("&")[0]))
        self.tu, self.tt = self.teacher(); self.t, _ = self.api_login("01011111111")
        g = data(self.t.post("groups", {"name": "ر", "stage": "ثانوي", "grade_level": "3", "monthly_fee_piasters": 20000})[1])["id"]
        self.st = data(self.t.post("students", {"full_name": "طالب سري", "parent_phone": "01033333330", "group_id": g})[1])["id"]

class Permissions(P7):
    def test_least_privilege(self):
        a, _ = self.mk_admin("01088888801", [])
        for m, p in (("get", "admin/users"), ("get", "admin/stats"), ("get", "admin/audit-logs"), ("get", "admin/support-requests"), ("get", "admin/teachers/list")): self.assertEqual(getattr(a, m)(p)[0], 403, p)
        self.assertEqual(a.post("admin/teachers", {"full_name": "x", "phone": "01012121212", "password": PW})[0], 403)
        b, _ = self.mk_admin("01088888802", ["stats.view"]); self.assertEqual(b.get("admin/stats")[0], 200); self.assertEqual(b.get("admin/users")[0], 403)
        self.assertEqual(data(b.get("admin/stats")[1])["students"], 1)
    def test_super_admin_only_endpoints(self):
        a, _ = self.mk_admin("01088888801", list(["users.manage", "audit.view", "stats.view", "support.handle", "teachers.create"]))
        for m, p, b in (("get", "super-admin/admins/list", None), ("get", "super-admin/settings", None), ("post", "super-admin/support-grants", {})): self.assertEqual((getattr(a, m)(p) if b is None else getattr(a, m)(p, b))[0], 403, p)
        self.assertEqual(self.t.get("admin/stats")[0], 403); self.assertEqual(self.t.get("super-admin/settings")[0], 403)
    def test_unknown_permission_refused_and_edit_permissions_audited(self):
        self.assertEqual(self.sa.post("super-admin/admins/list", {"full_name": "x", "phone": "01088888803", "password": PW, "permissions": ["everything"]})[0], 400)
        a, uid = self.mk_admin("01088888801", ["stats.view"]); self.assertEqual(a.get("admin/users")[0], 403)
        self.assertEqual(self.sa.patch(f"super-admin/admins/{uid}", {"permissions": ["users.manage"]})[0], 200); self.assertEqual(a.get("admin/users")[0], 200)
        with connection.cursor() as c: c.execute("SELECT before,after FROM audit_logs WHERE action='superadmin.admin_permissions'"); self.assertEqual(len(c.fetchall()), 1)

class Accounts(P7):
    def test_disable_teacher_kills_session_and_login(self):
        a, _ = self.mk_admin("01088888801", ["users.manage"]); tid = str(self.tu.id)
        self.assertEqual(a.post(f"admin/users/{tid}/status", {"is_active": False})[0], 400)                 # reason required
        self.assertEqual(a.post(f"admin/users/{tid}/status", {"is_active": False, "reason": "طلب المعلم"})[0], 200)
        self.assertEqual(self.t.get("auth/me")[0], 401); self.assertNotEqual(Api().login("01011111111", PW)[0], 200)
        self.assertEqual(a.post(f"admin/users/{tid}/status", {"is_active": True, "reason": "رجع"})[0], 200); self.assertEqual(Api().login("01011111111", PW)[0], 200)
    def test_admin_cannot_touch_admins_or_self_or_last_super(self):
        a, aid = self.mk_admin("01088888801", ["users.manage"]); b, bid = self.mk_admin("01088888802", [])
        self.assertEqual(a.post(f"admin/users/{bid}/status", {"is_active": False, "reason": "x"})[0], 403); self.assertEqual(a.post(f"admin/users/{self.sa_id}/status", {"is_active": False, "reason": "x"})[0], 403)
        self.assertEqual(a.post(f"admin/users/{aid}/status", {"is_active": False, "reason": "x"})[0], 400)
        self.assertEqual(self.sa.post(f"admin/users/{self.sa_id}/status", {"is_active": False, "reason": "x"})[0], 400)               # self
        s2, sid2 = self.mk_admin("01088888809", [], role="super_admin"); self.assertEqual(self.sa.post(f"admin/users/{sid2}/status", {"is_active": False, "reason": "x"})[0], 200)
        self.assertEqual(self.sa.patch(f"super-admin/admins/{bid}", {"is_active": False})[0], 200); self.assertEqual(b.get("auth/me")[0], 401)
    def test_admin_search_hides_admin_accounts_and_lists_teachers_without_private_data(self):
        a, _ = self.mk_admin("01088888801", ["users.manage"]); r = data(a.get("admin/users?q=0108")[1]); self.assertEqual(r, [])
        self.assertEqual(len(data(a.get("admin/users?q=أ. محمد")[1])), 1)
        tl = data(a.get("admin/teachers/list")[1]); self.assertEqual(tl[0]["students_count"], 1); self.assertNotIn("طالب سري", str(tl))
    def test_registration_switch(self):
        self.assertEqual(self.sa.put("super-admin/settings", {"registration_open": False})[0], 200)
        self.assertEqual(err(Api().post("auth/register-teacher", {"full_name": "جديد", "phone": "01055555555", "password": PW})[1]), "REGISTRATION_CLOSED")
        self.assertEqual(data(Api().get("public/settings")[1])["registration_open"], False)
        self.assertEqual(self.sa.put("super-admin/settings", {"bogus": 1})[0], 400); self.assertEqual(self.sa.put("super-admin/settings", {"registration_open": "yes"})[0], 400)
        self.sa.put("super-admin/settings", {"registration_open": True}); self.assertEqual(Api().post("auth/register-teacher", {"full_name": "جديد", "phone": "01055555555", "password": PW})[0], 200)

class Support(P7):
    def setUp(self):
        super().setUp(); self.a, self.aid = self.mk_admin("01088888801", ["support.handle", "audit.view"]); self.req = data(self.t.post("support/requests", {"subject": "مشكلة", "body": "تفاصيل"})[1])["id"]
    def test_no_access_without_grant(self):
        self.a.patch(f"admin/support-requests/{self.req}", {"take": True})
        for p in ("students", "dues"): self.assertEqual(self.a.get(f"admin/support-requests/{self.req}/{p}")[0], 403)
    def test_teacher_grant_flow_scoped_logged_revocable(self):
        self.assertEqual(self.t.post(f"support/requests/{self.req}/grants", {"scope": "read_students", "hours": 2})[0], 409)       # not yet assigned
        self.a.patch(f"admin/support-requests/{self.req}", {"take": True}); self.assertEqual(self.t.post(f"support/requests/{self.req}/grants", {"scope": "read_students", "hours": 100})[0], 400)
        self.assertEqual(self.t.post(f"support/requests/{self.req}/grants", {"scope": "read_attendance", "hours": 2})[0], 400)
        s, j = self.t.post(f"support/requests/{self.req}/grants", {"scope": "read_students", "hours": 2}); self.assertEqual(s, 201, j); gid = data(j)["id"]
        r = data(self.a.get(f"admin/support-requests/{self.req}/students")[1]); self.assertEqual(r[0]["full_name"], "طالب سري")
        self.assertEqual(self.a.get(f"admin/support-requests/{self.req}/dues")[0], 403)                                             # other scope not granted
        with connection.cursor() as c: c.execute("SELECT count(*) FROM audit_logs WHERE action='admin.support_access'"); self.assertEqual(c.fetchone()[0], 1)
        self.assertEqual(self.t.post(f"support/grants/{gid}/revoke")[0], 200); self.assertEqual(self.a.get(f"admin/support-requests/{self.req}/students")[0], 403)
    def test_expired_grant_and_closing_ticket_end_access(self):
        self.a.patch(f"admin/support-requests/{self.req}", {"take": True}); self.t.post(f"support/requests/{self.req}/grants", {"scope": "read_students", "hours": 1})
        with connection.cursor() as c: c.execute("UPDATE support_access_grants SET expires_at=now()-interval '1 minute', created_at=now()-interval '2 hours'")
        self.assertEqual(self.a.get(f"admin/support-requests/{self.req}/students")[0], 403)
        self.t.post(f"support/requests/{self.req}/grants", {"scope": "read_finance", "hours": 1}); self.assertEqual(self.a.get(f"admin/support-requests/{self.req}/dues")[0], 200)
        self.a.patch(f"admin/support-requests/{self.req}", {"status": "closed"}); self.assertEqual(self.a.get(f"admin/support-requests/{self.req}/dues")[0], 403)
    def test_other_admin_and_other_teacher_cannot_use_or_grant(self):
        self.a.patch(f"admin/support-requests/{self.req}", {"take": True}); self.t.post(f"support/requests/{self.req}/grants", {"scope": "read_students", "hours": 1})
        b, _ = self.mk_admin("01088888802", ["support.handle"]); self.assertEqual(b.get(f"admin/support-requests/{self.req}/students")[0], 403)
        self.teacher("01022222222", "آخر"); o, _ = self.api_login("01022222222"); self.assertEqual(o.post(f"support/requests/{self.req}/grants", {"scope": "read_students", "hours": 1})[0], 404)
    def test_super_admin_policy_grant_needs_reason_and_is_audited(self):
        body = {"request_id": self.req, "admin_user_id": self.aid, "scope": "read_students", "hours": 1}
        self.assertEqual(self.sa.post("super-admin/support-grants", body)[0], 400); self.assertEqual(self.sa.post("super-admin/support-grants", {**body, "reason": "بلاغ عاجل"})[0], 201)
        self.assertEqual(self.a.get(f"admin/support-requests/{self.req}/students")[0], 200)
        with connection.cursor() as c: c.execute("SELECT count(*) FROM audit_logs WHERE action='superadmin.support_grant'"); self.assertEqual(c.fetchone()[0], 1)
    def test_db_caps_grant_duration(self):
        with self.assertRaises(DatabaseError), transaction.atomic(), connection.cursor() as c:
            c.execute("INSERT INTO support_access_grants(tenant_id,admin_user_id,support_request_id,scope,granted_by,expires_at) SELECT tenant_id,%s,id,'read_students',requester_user_id,now()+interval '30 days' FROM support_requests", [self.aid])

class Audit(P7):
    def test_admin_sees_only_operational_log_super_sees_all_and_it_is_append_only(self):
        self.t.post("groups", {"name": "ب", "stage": "ثانوي", "grade_level": "3", "monthly_fee_piasters": 1})
        a, _ = self.mk_admin("01088888801", ["audit.view"]); mine = data(a.get("admin/audit-logs")[1])["items"]; allr = data(self.sa.get("admin/audit-logs")[1])["items"]
        self.assertTrue(all(x["action"].split(".")[0] in ("auth", "admin", "superadmin", "support") for x in mine)); self.assertGreater(len(allr), len(mine)); self.assertTrue(any(x["action"].startswith("student") or x["action"].startswith("group") for x in allr))
        with self.assertRaises(DatabaseError), transaction.atomic(), connection.cursor() as c: c.execute("DELETE FROM audit_logs")
    def test_pagination(self):
        p1 = data(self.sa.get("admin/audit-logs?limit=2")[1]); self.assertEqual(len(p1["items"]), 2); p2 = data(self.sa.get(f"admin/audit-logs?limit=2&before={p1['next_before']}")[1]); self.assertTrue(int(p2["items"][0]["id"]) < int(p1["items"][-1]["id"]))
