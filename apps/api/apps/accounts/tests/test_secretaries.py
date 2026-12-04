from apps.accounts import services as svc
from apps.accounts.models import TenantMembership, SecretaryPermission, User
from .helpers import *

class SecretaryFlow(Base):
    def setUp(self):
        super().setUp(); self.tu, self.tt = self.teacher(); self.ta, _ = self.api_login("01011111111")

    def invite(self, a=None, phone="01022222222", perms=("attendance.correct",)):
        a = a or self.ta; s, j = a.post("secretaries", {"full_name": "منى", "phone": phone, "permissions": list(perms)}); return s, j

    def test_invite_gives_prefilled_whatsapp_link_and_never_claims_sent(self):
        s, j = self.invite(); self.assertEqual(s, 201, j); d = data(j)["delivery"]
        self.assertEqual((d["provider"], d["sent"]), ("wa_me", False)); self.assertTrue(d["wa_link"].startswith("https://wa.me/201022222222?text="))
        self.assertIn("accept-invite%3Ftoken%3D", d["wa_link"])

    def test_accept_creates_secretary_with_only_granted_permissions(self):
        s, j = self.invite(); tok = self.token_from_url(data(j)["invite_url"]); a = Api()
        s, j = a.get(f"auth/invite/{tok}"); self.assertEqual((s, data(j)["kind"], data(j)["account_exists"]), (200, "secretary", False))
        s, j = a.post("auth/accept-invite", {"token": tok, "password": PW}); self.assertEqual(s, 200, j); self.assertEqual(data(j)["redirect"], "/secretary/dashboard")
        m = TenantMembership.objects.get(role="secretary"); self.assertEqual(list(SecretaryPermission.objects.filter(membership=m).values_list("permission", flat=True)), ["attendance.correct"])
        self.assertEqual(a.post("auth/accept-invite", {"token": tok, "password": PW})[1]["error"]["code"], "INVITE_INVALID")   # one use only
        self.assertEqual(a.get("secretaries")[0], 403)                                                                       # cannot manage staff
        self.assertEqual(a.patch(f"secretaries/{m.id}", {"permissions": ["prices.edit"]})[0], 403)                          # cannot edit own permissions

    def test_invite_expiry_and_tampered_token(self):
        s, j = self.invite(); tok = self.token_from_url(data(j)["invite_url"])
        from django.db import connection
        with connection.cursor() as c: c.execute("UPDATE invitations SET expires_at = now() - interval '1 second'")
        self.assertEqual(Api().post("auth/accept-invite", {"token": tok, "password": PW})[0], 404)
        self.assertEqual(Api().post("auth/accept-invite", {"token": "x" * 32, "password": PW})[0], 404)

    def test_disable_secretary_kills_live_session_immediately_and_reenable_restores(self):
        s, j = self.invite(); tok = self.token_from_url(data(j)["invite_url"]); sa = Api(); sa.post("auth/accept-invite", {"token": tok, "password": PW})
        self.assertEqual(sa.get("dashboard/secretary")[0], 200)
        m = TenantMembership.objects.get(role="secretary")
        s, j = self.ta.patch(f"secretaries/{m.id}", {"is_active": False}); self.assertEqual(s, 200, j)
        self.assertEqual(sa.get("dashboard/secretary")[0], 401)
        self.assertEqual(Api().login("01022222222")[1]["error"]["code"], "NO_ACCESS")
        self.ta.patch(f"secretaries/{m.id}", {"is_active": True}); self.assertEqual(Api().login("01022222222")[0], 200)

    def test_permissions_can_be_changed_and_unknown_permission_rejected(self):
        s, j = self.invite(); tok = self.token_from_url(data(j)["invite_url"]); Api().post("auth/accept-invite", {"token": tok, "password": PW})
        m = TenantMembership.objects.get(role="secretary")
        self.assertEqual(self.ta.patch(f"secretaries/{m.id}", {"permissions": ["prices.edit", "reports.view"]})[1]["data"]["permissions"], ["prices.edit", "reports.view"])
        self.assertEqual(self.ta.patch(f"secretaries/{m.id}", {"permissions": ["delete.payments"]})[0], 400)
        self.assertEqual(self.invite(phone="01077777777", perms=("delete.payments",))[0], 400)

    def test_other_teacher_cannot_touch_my_secretary(self):
        s, j = self.invite(); tok = self.token_from_url(data(j)["invite_url"]); Api().post("auth/accept-invite", {"token": tok, "password": PW})
        m = TenantMembership.objects.get(role="secretary"); self.teacher("01099999999", "معلم آخر"); b, _ = self.api_login("01099999999")
        self.assertEqual(b.patch(f"secretaries/{m.id}", {"is_active": False})[0], 404)
        self.assertEqual(b.get("secretaries")[1]["data"], [])
        u = User.objects.get(phone_e164="+201022222222"); self.assertEqual(b.post("recovery-codes", {"user_id": str(u.id)})[0], 404)

    def test_existing_user_must_login_as_that_phone_to_accept(self):
        self.teacher("01099999999", "معلم 2"); other, _ = self.api_login("01099999999")
        s, j = other.post("secretaries", {"full_name": "المعلم الأول", "phone": "01011111111", "permissions": []})   # invite the first teacher as secretary
        tok = self.token_from_url(data(j)["invite_url"]); anon = Api()
        s, j = anon.post("auth/accept-invite", {"token": tok, "password": PW}); self.assertEqual((s, err(j)), (409, "LOGIN_REQUIRED"))
        s, j = other.post("auth/accept-invite", {"token": tok}); self.assertEqual((s, err(j)), (409, "LOGIN_REQUIRED"))   # logged in as a different phone
        self.assertEqual(self.ta.post("auth/accept-invite", {"token": tok})[0], 200)
        s, j = Api().login("01011111111"); self.assertEqual(len(data(j)["contexts"]), 2)                               # teacher in own tenant + secretary elsewhere
