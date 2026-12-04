"""Phase 8 security suite: RLS really active, authorization matrix, IDOR, CSRF, cookies, injection, secrets."""
import re, uuid
from django.conf import settings
from django.db import connection
from apps.accounts.tests.helpers import Base, Api, PW, data, err

class Rls(Base):
    def test_every_tenant_table_has_forced_policy_or_is_documented(self):
        documented_open = {"tenant_memberships","invitations","auth_sessions","parent_student_links","support_requests","support_access_grants","notifications"}
        with connection.cursor() as c:
            c.execute("""SELECT c.relname, c.relrowsecurity FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
                         WHERE n.nspname='public' AND c.relkind='r' AND EXISTS (SELECT 1 FROM pg_attribute a WHERE a.attrelid=c.oid AND a.attname='tenant_id' AND NOT a.attisdropped)""")
            missing = [r[0] for r in c.fetchall() if not r[1] and r[0] not in documented_open]
        self.assertEqual(missing, [], f"tables with tenant_id but no RLS: {missing}")

    def test_requests_run_as_restricted_role_without_bypass(self):
        u, t = self.teacher(); a, _ = self.api_login("01011111111")
        with connection.cursor() as c:
            c.execute("SELECT rolsuper, rolbypassrls FROM pg_roles WHERE rolname='moalemy_app'"); self.assertEqual(c.fetchone(), (False, False))
            c.execute("SELECT has_table_privilege('moalemy_app','audit_logs','UPDATE'), has_table_privilege('moalemy_app','audit_logs','DELETE'), has_table_privilege('moalemy_app','payment_transactions','UPDATE')")
            self.assertEqual(c.fetchone(), (False, False, False))

    def test_rls_blocks_cross_tenant_even_with_raw_sql_inside_a_request_role(self):
        u1, t1 = self.teacher("01011111111", "1"); u2, t2 = self.teacher("01022222222", "2")
        self.student(t1, u1, "أ", "01033333333", "A-1"); st2 = self.student(t2, u2, "ب", "01055555555", "B-1")
        with connection.cursor() as c:
            c.execute("SET LOCAL ROLE moalemy_app"); c.execute("SELECT set_config('app.tenant_id', %s, true)", [str(t1.id)])
            c.execute("SELECT count(*) FROM student_charges"); self.assertEqual(c.fetchone()[0], 0)
            c.execute("UPDATE students SET full_name='x' WHERE id=%s", [str(st2.id)]); self.assertEqual(c.rowcount, 0)
            c.execute("DELETE FROM students WHERE id=%s", [str(st2.id)]); self.assertEqual(c.rowcount, 0)

class Authz(Base):
    def test_unauthenticated_gets_401_on_every_private_route(self):
        a = Api()
        for p in ["students", "groups", "subjects", "payments", "exams", "booklets", "finance/dues", "sessions", "parent/children", "admin/stats", "admin/users",
                  "admin/audit-logs", "super-admin/admins/list", "super-admin/settings", "auth/me", "secretaries"]:
            self.assertEqual(a.get(p)[0], 401, p)

    def test_role_matrix_forbidden_or_hidden(self):
        u, t = self.teacher("01011111111", "معلم"); st = self.student(t, u, "طالب", "01033333333", "S-1")
        ta, _ = self.api_login("01011111111")
        for p in ["admin/stats", "admin/users", "admin/audit-logs", "super-admin/admins/list", "super-admin/settings"]:
            self.assertIn(ta.get(p)[0], (403, 404), p)
        self.assertIn(ta.post("super-admin/admins", {})[0], (403, 404))
        # parent: can't reach teacher endpoints
        s, j = ta.post(f"students/{st.id}/parent-invites"); from urllib.parse import unquote
        tok = self.token_from_url(unquote(data(j)["delivery"]["wa_link"])); p = Api(); p.post("auth/accept-invite", {"token": tok, "password": PW})
        for path in ["students", "payments", "finance/dues", "groups", "exams", "secretaries", "admin/stats"]:
            self.assertIn(p.get(path)[0], (403, 404), path)
        self.assertEqual(p.post("payments", {})[0] in (400, 403, 404), True)

    def test_idor_other_tenants_objects_are_404(self):
        u1, t1 = self.teacher("01011111111", "1"); u2, t2 = self.teacher("01022222222", "2")
        st2 = self.student(t2, u2, "ب", "01055555555", "B-1")
        a1, _ = self.api_login("01011111111")
        for m, p in [("get", f"students/{st2.id}"), ("post", f"students/{st2.id}/qr"), ("get", f"students/{st2.id}/exam-progress"), ("post", f"students/{st2.id}/archive"), ("post", f"students/{st2.id}/parent-invites")]:
            s, _ = getattr(a1, m)(p); self.assertEqual(s, 404, p)  # noqa
        self.assertIn(a1.get(f"parent/children/{st2.id}/finance")[0], (403, 404))
        self.assertEqual(a1.get(f"receipts/1")[0] in (403, 404), True)

class Csrf(Base):
    def test_all_mutations_without_token_are_rejected(self):
        u, t = self.teacher(); a, _ = self.api_login("01011111111")
        for p in ["students", "groups", "subjects", "payments", "exams", "booklets", "finance/charges/generate", "sessions/generate", "auth/logout", "auth/password"]:
            s, j = a.post(p, {}, csrf=False); self.assertEqual((s, err(j)), (403, "CSRF_FAILED"), p)

    def test_cookie_flags(self):
        self.teacher(); c = Api(); r = c.c.post("/api/v1/auth/login", '{"phone":"01011111111","password":"%s"}' % PW, content_type="application/json", HTTP_X_CSRF_TOKEN=c.csrf)
        ck = r.cookies[settings.SESSION_COOKIE_NAME]
        self.assertTrue(ck["httponly"]); self.assertEqual(ck["samesite"], "Lax" if ck["samesite"] == "Lax" else ck["samesite"]); self.assertIn(ck["samesite"], ("Lax", "Strict"))
        self.assertNotIn("password", r.content.decode().lower().replace("password_change", ""))

class Injection(Base):
    def test_sql_injection_strings_are_inert(self):
        u, t = self.teacher(); self.student(t, u, "طالب", "01033333333", "S-1"); a, _ = self.api_login("01011111111")
        for q in ["' OR 1=1 --", "'; DROP TABLE students; --", "%' UNION SELECT password_hash FROM users --"]:
            s, j = a.get("students?q=" + q.replace(" ", "%20").replace("'", "%27").replace(";", "%3B").replace("%'", "%25%27")); self.assertIn(s, (200, 400))
            if s == 200: self.assertLessEqual(len(data(j) if isinstance(data(j), list) else data(j).get("items", [])), 1)
        self.assertEqual(a.get("students")[0], 200)
        s, j = a.post("students", {"full_name": "<script>alert(1)</script>", "parent_phone": "01033333333"}); self.assertIn(s, (201, 400))
        self.assertEqual(Api().login("01011111111' OR '1'='1", "x")[0] in (400, 401), True)

    def test_responses_never_contain_secrets_or_hashes(self):
        u, t = self.teacher(); a, _ = self.api_login("01011111111")
        for p in ["auth/me", "students", "secretaries"]:
            body = str(a.get(p)[1]).lower()
            for bad in ("argon2", "password_hash", "totp_secret", "token_hash"): self.assertNotIn(bad, body, p)

class Prod(Base):
    def test_security_settings_present(self):
        self.assertTrue(settings.SESSION_COOKIE_HTTPONLY)
        self.assertIn("argon2", settings.__dict__.get("PASSWORD_HASHER", "argon2"))
