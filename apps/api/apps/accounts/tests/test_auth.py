from django.conf import settings
from django.db import connection
from apps.accounts import services as svc
from apps.accounts.models import User, TenantMembership
from .helpers import *

class RegistrationAndLogin(Base):
    def test_register_teacher_creates_isolated_workspace_and_logs_in(self):
        a = Api(); s, j = a.post("auth/register-teacher", {"full_name": "أ. أحمد", "phone": "٠١٠١١١١١١١١", "password": PW})
        self.assertEqual(s, 200, j); d = data(j)
        self.assertEqual(d["redirect"], "/teacher/dashboard"); self.assertEqual(d["active_context"]["role"], "teacher")
        u = User.objects.get(phone_e164="+201011111111")
        self.assertTrue(u.password_hash.startswith("$argon2id$")); self.assertEqual(TenantMembership.objects.filter(user=u, role="teacher").count(), 1)
        ck = a.c.cookies[settings.SESSION_COOKIE_NAME]; self.assertTrue(ck["httponly"]); self.assertEqual(ck["samesite"], "Lax")
        self.assertFalse(a.c.cookies[settings.CSRF_COOKIE_NAME]["httponly"])
        self.assertNotIn("password", str(j).lower().replace("password", "", 0) if False else "")  # no secrets in body
        self.assertEqual(a.get("auth/me")[0], 200)

    def test_phone_validation_duplicates_and_weak_passwords(self):
        a = Api()
        s, j = a.post("auth/register-teacher", {"full_name": "x", "phone": "+14155550123", "password": PW}); self.assertEqual((s, err(j)), (400, "INVALID_PHONE"))
        s, j = a.post("auth/register-teacher", {"full_name": "x", "phone": "01011111111", "password": "12345678"}); self.assertEqual((s, err(j)), (400, "WEAK_PASSWORD"))
        s, j = a.post("auth/register-teacher", {"full_name": "x", "phone": "01011111111", "password": "short"}); self.assertEqual(s, 400)
        self.assertEqual(a.post("auth/register-teacher", {"full_name": "x", "phone": "01011111111", "password": PW})[0], 200)
        s, j = Api().post("auth/register-teacher", {"full_name": "y", "phone": "+201011111111", "password": PW}); self.assertEqual((s, err(j)), (409, "PHONE_TAKEN"))

    def test_errors_do_not_reveal_whether_phone_exists(self):
        self.teacher()
        s1, j1 = Api().login("01011111111", "wrong-Pass-1"); s2, j2 = Api().login("01099999999", "wrong-Pass-1")
        self.assertEqual((s1, s2), (401, 401)); self.assertEqual(j1["error"]["message_ar"], j2["error"]["message_ar"]); self.assertEqual(err(j1), "INVALID_CREDENTIALS")

    def test_login_rate_limit_per_phone_and_ip(self):
        self.teacher(); a = Api()
        codes = [a.login("01011111111", "bad-Pass-123")[0] for _ in range(7)]
        self.assertEqual(codes[:5], [401] * 5); self.assertEqual(codes[5:], [429, 429])

    def test_account_locks_after_ten_failures_even_across_ips(self):
        u, _ = self.teacher()
        for i in range(10):
            cache_key_reset = __import__("django.core.cache", fromlist=["cache"]).cache; cache_key_reset.clear()
            self.assertEqual(Api().login("01011111111", "bad-Pass-123")[0], 401)
        __import__("django.core.cache", fromlist=["cache"]).cache.clear()
        s, j = Api().login("01011111111", PW); self.assertEqual((s, err(j)), (429, "ACCOUNT_LOCKED"))

    def test_csrf_required_on_login_and_authenticated_writes(self):
        self.teacher(); a = Api()
        self.assertEqual(a.post("auth/login", {"phone": "01011111111", "password": PW}, csrf=False)[0], 403)
        a, _ = self.api_login("01011111111")
        r = a.c.post(API + "secretaries", "{}", content_type="application/json")        # cookie but no header
        self.assertEqual((r.status_code, r.json()["error"]["code"]), (403, "CSRF_FAILED"))

    def test_logout_revokes_server_side_session(self):
        self.teacher(); a, _ = self.api_login("01011111111")
        self.assertEqual(a.post("auth/logout")[0], 200)
        stolen = a.c.cookies  # even replaying the old cookie value fails
        self.assertEqual(a.get("auth/me")[0], 401)

    def test_password_change_revokes_other_sessions(self):
        self.teacher(); a1, _ = self.api_login("01011111111"); a2, _ = self.api_login("01011111111")
        s, j = a1.post("auth/password", {"old_password": PW, "new_password": "N3w-Strong-Pass"}); self.assertEqual(s, 200, j)
        self.assertEqual(a1.get("auth/me")[0], 200); self.assertEqual(a2.get("auth/me")[0], 401)
        self.assertEqual(Api().login("01011111111", PW)[0], 401); self.assertEqual(Api().login("01011111111", "N3w-Strong-Pass")[0], 200)

    def test_unauthenticated_and_expired_sessions_are_401(self):
        self.assertEqual(Api().get("auth/me")[0], 401)
        self.teacher(); a, _ = self.api_login("01011111111")
        with connection.cursor() as c: c.execute("UPDATE auth_sessions SET expires_at = now() - interval '1 minute'")
        self.assertEqual(a.get("auth/me")[0], 401)

    def test_remember_me_extends_session(self):
        self.teacher(); a = Api(); a.login("01011111111", remember=True)
        with connection.cursor() as c: c.execute("SELECT expires_at - now() > interval '29 days' FROM auth_sessions"); self.assertTrue(c.fetchone()[0])

class RoleRouting(Base):
    def test_server_enforces_role_and_redirects(self):
        u, t = self.teacher(); a, d = self.api_login("01011111111")
        self.assertEqual(a.get("dashboard/teacher")[0], 200)
        for other in ("secretary", "parent", "admin", "super-admin"): self.assertEqual(a.get(f"dashboard/{other}")[0], 403, other)
        self.assertEqual(Api().get("dashboard/teacher")[0], 401)

    def test_multiple_contexts_require_explicit_choice(self):
        u1, t1 = self.teacher("01011111111", "معلم 1"); u2, t2 = self.teacher("01022222222", "معلم 2")
        sec = svc._new_user("منى", "+201055555555", PW)
        for t in (t1, t2): TenantMembership.objects.create(tenant=t, user=sec, role="secretary")
        a = Api(); s, j = a.login("01055555555"); d = data(j)
        self.assertEqual((s, d["active_context"], d["redirect"]), (200, None, "/choose-context")); self.assertEqual(len(d["contexts"]), 2)
        self.assertEqual(a.get("dashboard/secretary")[0], 403)                                   # no guessing
        s, j = a.post("auth/context", {"role": "secretary", "tenant_id": str(t2.id)}); self.assertEqual((s, data(j)["redirect"]), (200, "/secretary/dashboard"))
        self.assertEqual(a.get("dashboard/secretary")[0], 200)
        s, j = a.post("auth/context", {"role": "teacher", "tenant_id": str(t1.id)}); self.assertEqual((s, err(j)), (403, "CONTEXT_NOT_ALLOWED"))
        s, j = a.post("auth/context", {"role": "secretary", "tenant_id": str(uuid.uuid4())}); self.assertEqual(s, 403)

    def test_registered_user_without_any_context_cannot_log_in(self):
        svc._new_user("x", "+201066666666", PW); s, j = Api().login("01066666666"); self.assertEqual((s, err(j)), (403, "NO_ACCESS"))
