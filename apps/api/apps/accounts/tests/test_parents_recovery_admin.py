import json
from unittest import mock
from django.db import connection
from django.test import override_settings
from apps.accounts import services as svc
from apps.accounts.models import User, ParentStudentLink, PlatformRoleAssignment
from core import notify, phone as ph, crypto
from .helpers import *

class ParentFlow(Base):
    def setUp(self):
        super().setUp(); self.tu, self.tt = self.teacher(); self.ta, _ = self.api_login("01011111111")
        self.st = self.student(self.tt, self.tu)

    def test_parent_invite_accept_links_only_that_student(self):
        s, j = self.ta.post(f"students/{self.st.id}/parent-invites"); self.assertEqual(s, 201, j)
        d = data(j)["delivery"]; self.assertFalse(d["sent"]); self.assertTrue(d["wa_link"].startswith("https://wa.me/201033333333?text="))
        from apps.accounts.models import Invitation
        # token is not returned in the API body; it only travels in the WhatsApp link text
        from urllib.parse import unquote; tok = self.token_from_url(unquote(d["wa_link"]))
        a = Api(); s, j = a.get(f"auth/invite/{tok}"); self.assertEqual(data(j)["kind"], "parent")
        s, j = a.post("auth/accept-invite", {"token": tok, "password": PW}); self.assertEqual((s, data(j)["redirect"]), (200, "/parent/dashboard"), j)
        self.assertEqual(ParentStudentLink.objects.get().status, "verified")
        self.assertEqual(a.get("dashboard/parent")[0], 200); self.assertEqual(a.get("dashboard/teacher")[0], 403); self.assertEqual(a.get("secretaries")[0], 403)

    def test_parent_with_children_at_two_teachers_gets_picker(self):
        u2, t2 = self.teacher("01022222222", "معلم 2"); st2 = self.student(t2, u2, "سلمى", "01033333333", "ST-2001")
        b, _ = self.api_login("01022222222")
        for api, st in ((self.ta, self.st), (b, st2)):
            s, j = api.post(f"students/{st.id}/parent-invites"); from urllib.parse import unquote
            tok = self.token_from_url(unquote(data(j)["delivery"]["wa_link"]))
            r = Api().post("auth/accept-invite", {"token": tok, "password": PW}) if not User.objects.filter(phone_e164="+201033333333").exists() else None
            if r is None:                                      # existing account: must be logged in as that parent
                p = Api(); p.login("01033333333"); s, j = p.post("auth/accept-invite", {"token": tok}); self.assertEqual(s, 200, j)
        a = Api(); s, j = a.login("01033333333"); d = data(j)
        # one parent account = one parent context spanning every teacher (children grouped by teacher on the dashboard)
        self.assertEqual([c["role"] for c in d["contexts"]], ["parent"]); self.assertEqual(d["redirect"], "/parent/dashboard")
        self.assertEqual(ParentStudentLink.objects.filter(parent_user__phone_e164="+201033333333", status="verified").values("tenant_id").distinct().count(), 2)

    def test_secretary_can_invite_parent_only_in_own_tenant(self):
        s, j = self.ta.post("secretaries", {"full_name": "منى", "phone": "01044444444", "permissions": []}); tok = self.token_from_url(data(j)["invite_url"])
        sa = Api(); sa.post("auth/accept-invite", {"token": tok, "password": PW})
        self.assertEqual(sa.post(f"students/{self.st.id}/parent-invites")[0], 201)
        u2, t2 = self.teacher("01022222222", "معلم 2"); st2 = self.student(t2, u2, "سلمى", "01055555555", "ST-2001")
        self.assertEqual(sa.post(f"students/{st2.id}/parent-invites")[0], 404)
        self.assertEqual(Api().post(f"students/{self.st.id}/parent-invites")[0], 401)

    def test_parent_cannot_invite_or_manage(self):
        s, j = self.ta.post(f"students/{self.st.id}/parent-invites"); from urllib.parse import unquote
        tok = self.token_from_url(unquote(data(j)["delivery"]["wa_link"])); p = Api(); p.post("auth/accept-invite", {"token": tok, "password": PW})
        self.assertEqual(p.post(f"students/{self.st.id}/parent-invites")[0], 403); self.assertEqual(p.post("recovery-codes", {"user_id": str(self.tu.id)})[0], 403)

class Recovery(Base):
    def setUp(self):
        super().setUp(); self.tu, self.tt = self.teacher(); self.ta, _ = self.api_login("01011111111")
        s, j = self.ta.post("secretaries", {"full_name": "منى", "phone": "01044444444", "permissions": []}); Api().post("auth/accept-invite", {"token": self.token_from_url(data(j)["invite_url"]), "password": PW})
        self.sec = User.objects.get(phone_e164="+201044444444")

    def test_teacher_issues_code_secretary_resets_password_and_old_sessions_die(self):
        old, _ = self.api_login("01044444444")
        s, j = self.ta.post("recovery-codes", {"user_id": str(self.sec.id)}); self.assertEqual(s, 201, j); code = data(j)["code"]
        self.assertTrue(data(j)["delivery"]["wa_link"].startswith("https://wa.me/201044444444")); self.assertFalse(data(j)["delivery"]["sent"])
        with connection.cursor() as c: c.execute("SELECT token_hash FROM invitations WHERE kind='recovery'"); self.assertNotEqual(bytes(c.fetchone()[0]), code.encode())
        a = Api(); self.assertEqual(a.post("auth/recover/confirm", {"phone": "01044444444", "code": "WRONG123", "new_password": "N3w-Strong-Pass"})[0], 400)
        s, j = a.post("auth/recover/confirm", {"phone": "01044444444", "code": code, "new_password": "N3w-Strong-Pass"}); self.assertEqual(s, 200, j)
        self.assertEqual(old.get("auth/me")[0], 401); self.assertEqual(Api().login("01044444444", "N3w-Strong-Pass")[0], 200)
        self.assertEqual(a.post("auth/recover/confirm", {"phone": "01044444444", "code": code, "new_password": "Another-Str0ng1"})[0], 400)   # single use

    def test_code_expires(self):
        code = data(self.ta.post("recovery-codes", {"user_id": str(self.sec.id)})[1])["code"]
        with connection.cursor() as c: c.execute("UPDATE invitations SET expires_at = now() - interval '1 second' WHERE kind='recovery'")
        self.assertEqual(Api().post("auth/recover/confirm", {"phone": "01044444444", "code": code, "new_password": "N3w-Strong-Pass"})[0], 400)

    def test_teacher_cannot_recover_outside_tenant_or_platform_accounts(self):
        u2, t2 = self.teacher("01022222222", "معلم 2")
        self.assertEqual(self.ta.post("recovery-codes", {"user_id": str(u2.id)})[0], 404)
        adm, _ = svc.create_admin(self.tu.id, "مدير", "01066666666", PW, "admin")
        self.assertEqual(self.ta.post("recovery-codes", {"user_id": str(adm.id)})[0], 403)

    def test_recovery_code_brute_force_is_rate_limited(self):
        a = Api(); codes = [a.post("auth/recover/confirm", {"phone": "01044444444", "code": f"BAD{i:05d}", "new_password": "N3w-Strong-Pass"})[0] for i in range(7)]
        self.assertEqual(codes[:5], [400] * 5); self.assertEqual(codes[5:], [429, 429])

class PlatformAccounts(Base):
    def setUp(self):
        super().setUp(); boot = svc._new_user("boot", "+201000000001", PW)
        PlatformRoleAssignment.objects.create(user=boot, role="super_admin", granted_by=boot)
        self.sa, self.uri = svc.create_admin(boot.id, "سوبر", "01077777777", PW, "super_admin")
        self.secret = self.uri.split("secret=")[1].split("&")[0]

    def totp(self): return crypto.totp_now(self.secret) if hasattr(crypto, "totp_now") else crypto.totp(self.secret)

    def test_platform_login_requires_totp(self):
        s, j = Api().login("01077777777"); self.assertEqual((s, err(j)), (401, "TOTP_REQUIRED"))
        s, j = Api().login("01077777777", totp_code="000000"); self.assertEqual((s, err(j)), (401, "TOTP_REQUIRED"))
        s, j = Api().login("01077777777", totp_code=self.totp()); self.assertEqual((s, data(j)["redirect"]), (200, "/super-admin/dashboard"), j)

    def test_super_admin_creates_admin_admin_creates_teacher_teacher_cannot_escalate(self):
        a = Api(); a.login("01077777777", totp_code=self.totp())
        s, j = a.post("super-admin/admins", {"full_name": "مدير", "phone": "01088888888", "password": PW, "role": "admin", "permissions": ["teachers.create"]}); self.assertEqual(s, 201, j); self.assertIn("otpauth://", data(j)["totp_provisioning_uri"])
        sec2 = data(j)["totp_provisioning_uri"].split("secret=")[1].split("&")[0]
        adm = Api(); s, j = adm.login("01088888888", totp_code=crypto.totp_now(sec2) if hasattr(crypto, "totp_now") else crypto.totp(sec2)); self.assertEqual(s, 200, j)
        self.assertEqual(adm.post("super-admin/admins", {"full_name": "x", "phone": "01099999999", "password": PW})[0], 403)
        s, j = adm.post("admin/teachers", {"full_name": "معلم", "phone": "01011111111", "password": PW}); self.assertEqual(s, 201, j)
        t, _ = self.api_login("01011111111")
        for p in ("admin/teachers", "super-admin/admins"): self.assertEqual(t.post(p, {"full_name": "x", "phone": "01012121212", "password": PW})[0], 403)

    def test_create_super_admin_command_only_once(self):
        from django.core.management import call_command
        with self.assertRaises(SystemExit): call_command("create_super_admin", phone="01012121212", name="x")

class PhoneAndNotify(Base):
    def test_egyptian_only_normalization(self):
        n = ph.normalize_eg if hasattr(ph, "normalize_eg") else None
        for raw in ("01012345678", "+201012345678", "00201012345678", "٠١٠١٢٣٤٥٦٧٨", "010 1234 5678", "201012345678"):
            self.assertEqual(svc.phone_or_400(raw), "+201012345678", raw)
        from core.responses import ApiError
        for bad in ("+14155550123", "01912345678", "0101234567", "abc", "", "+966501234567"):
            with self.assertRaises(ApiError, msg=bad): svc.phone_or_400(bad)

    def test_wa_me_link_has_no_plus_and_encoded_arabic(self):
        r = notify.WaMeProvider().send("recovery_code", "+201012345678", {"code": "ABCD2345", "hours": 1})
        self.assertFalse(r.sent); self.assertTrue(r.wa_link.startswith("https://wa.me/201012345678?text=")); self.assertIn("ABCD2345", r.wa_link); self.assertNotIn(" ", r.wa_link)

    @override_settings(WHATSAPP_PROVIDER="cloud_api", WHATSAPP_PHONE_NUMBER_ID="123", WHATSAPP_ACCESS_TOKEN="tok", WHATSAPP_SENDER="+201042084874")
    def test_cloud_api_sends_template_via_mocked_http(self):
        seen = {}
        class Resp:
            def __enter__(s): return s
            def __exit__(s, *a): pass
            def read(s): return b'{"messages":[{"id":"wamid.X"}]}'
        def opener(req, timeout=None): seen["url"] = req.full_url; seen["auth"] = req.get_header("Authorization"); seen["body"] = json.loads(req.data); return Resp()
        r = notify.CloudApiProvider(opener=opener).send("recovery_code", "+201012345678", {"code": "ABCD2345", "hours": 1})
        self.assertTrue(r.sent); self.assertEqual(r.provider_message_id, "wamid.X"); self.assertTrue(seen["url"].endswith("/123/messages")); self.assertEqual(seen["auth"], "Bearer tok")
        b = seen["body"]; self.assertEqual((b["to"], b["type"], b["template"]["name"]), ("201012345678", "template", "moalemy_recovery_code"))
        self.assertEqual([p["text"] for p in b["template"]["components"][0]["parameters"]], ["ABCD2345"])
        btn = b["template"]["components"][1]; self.assertEqual((btn["type"], btn["sub_type"], btn["index"], btn["parameters"][0]["text"]), ("button", "url", "0", "ABCD2345"))

    @override_settings(WHATSAPP_PROVIDER="cloud_api", WHATSAPP_PHONE_NUMBER_ID="123", WHATSAPP_ACCESS_TOKEN="tok")
    def test_cloud_api_invite_template_and_http_error_is_not_sent(self):
        import urllib.error, io
        seen = {}
        class Resp:
            def __enter__(s): return s
            def __exit__(s, *a): pass
            def read(s): return b'{"messages":[{"id":"wamid.Y"}]}'
        def ok(req, timeout=None): seen["b"] = json.loads(req.data); return Resp()
        r = notify.CloudApiProvider(opener=ok).send("invite_parent", "+201012345678", {"student": "س", "teacher": "م", "url": "https://x/y", "days": 7})
        self.assertTrue(r.sent); self.assertEqual([p["text"] for p in seen["b"]["template"]["components"][0]["parameters"]], ["س", "م", "https://x/y", "7"]); self.assertEqual(len(seen["b"]["template"]["components"]), 1)
        def bad(req, timeout=None): raise urllib.error.HTTPError(req.full_url, 400, "x", {}, io.BytesIO(b'{"error":{"code":131030,"message":"secret detail"}}'))
        r = notify.send_whatsapp("invite_parent", "+201012345678", {"student": "س", "teacher": "م", "url": "u", "days": 7}) if False else notify.CloudApiProvider(opener=bad).send("invite_parent", "+201012345678", {"student": "س", "teacher": "م", "url": "u", "days": 7})
        self.assertFalse(r.sent); self.assertEqual(r.error, "HTTP_400_META_131030")

    @override_settings(WHATSAPP_PROVIDER="cloud_api", WHATSAPP_PHONE_NUMBER_ID="123", WHATSAPP_ACCESS_TOKEN="tok")
    def test_cloud_api_hello_world_raw_template_for_meta_test_number(self):
        seen = {}
        class Resp:
            def __enter__(s): return s
            def __exit__(s, *a): pass
            def read(s): return b'{"messages":[{"id":"wamid.H"}]}'
        def opener(req, timeout=None): seen["body"] = json.loads(req.data); return Resp()
        r = notify.CloudApiProvider(opener=opener).send_raw_template("+201012345678", "hello_world", "en_US")
        self.assertTrue(r.sent); self.assertEqual(r.provider_message_id, "wamid.H")
        self.assertEqual(seen["body"]["template"], {"name": "hello_world", "language": {"code": "en_US"}})   # no components key

    @override_settings(WHATSAPP_PROVIDER="cloud_api", WHATSAPP_PHONE_NUMBER_ID="", WHATSAPP_ACCESS_TOKEN="")
    def test_cloud_api_unconfigured_or_failing_falls_back_and_never_claims_sent(self):
        r = notify.send_whatsapp("recovery_code", "+201012345678", {"code": "ABCD2345", "hours": 1})
        self.assertFalse(r.sent); self.assertEqual(r.error, "WHATSAPP_NOT_CONFIGURED"); self.assertTrue(r.wa_link)

class Rls(Base):
    def test_database_enforces_tenant_isolation_even_if_app_code_forgets(self):
        u1, t1 = self.teacher("01011111111", "1"); u2, t2 = self.teacher("01022222222", "2")
        self.student(t1, u1, "أ", "01033333333", "A-1"); self.student(t2, u2, "ب", "01055555555", "B-1")
        with connection.cursor() as c:
            c.execute("SET LOCAL ROLE moalemy_app")
            c.execute("SELECT set_config('app.user_id', %s, true), set_config('app.tenant_id', %s, true)", [str(u1.id), str(t1.id)])
            c.execute("SELECT code FROM students ORDER BY code"); self.assertEqual([r[0] for r in c.fetchall()], ["A-1"])
            c.execute("SELECT set_config('app.tenant_id', '', true)"); c.execute("SELECT count(*) FROM students"); self.assertEqual(c.fetchone()[0], 0)
            c.execute("SELECT set_config('app.tenant_id', %s, true)", [str(t2.id)])
            c.execute("UPDATE students SET full_name='hacked' WHERE tenant_id = %s", [str(t1.id)]); self.assertEqual(c.rowcount, 0)
            c.execute("RESET ROLE")
