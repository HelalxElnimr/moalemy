import secrets
from django.conf import settings
from django.db import connection
from rest_framework import serializers as s
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView
from drf_spectacular.utils import extend_schema
from core.auth import require, create_session, set_cookie, enforce_csrf_public
from core.ratelimit import hit
from core.responses import ApiError
from apps.accounts import services as svc
from apps.accounts.models import User, PlatformRoleAssignment

def ip_of(request): return (request.META.get("HTTP_X_FORWARDED_FOR", "").split(",")[0].strip() or request.META.get("REMOTE_ADDR") or None)

class In(s.Serializer): pass
class LoginIn(In):
    phone = s.CharField(); password = s.CharField(); remember = s.BooleanField(default=False); totp_code = s.CharField(required=False, allow_blank=True)
class RegisterIn(In):
    full_name = s.CharField(max_length=120); phone = s.CharField(); password = s.CharField(); tenant_name = s.CharField(required=False, allow_blank=True, max_length=120)
class ContextIn(In):
    role = s.CharField(); tenant_id = s.UUIDField(required=False, allow_null=True)
class AcceptIn(In):
    token = s.CharField(); password = s.CharField(required=False, allow_blank=True)
class PasswordIn(In):
    old_password = s.CharField(); new_password = s.CharField()
class RecoverConfirmIn(In):
    phone = s.CharField(); code = s.CharField(); new_password = s.CharField()
class SecretaryInviteIn(In):
    full_name = s.CharField(max_length=120); phone = s.CharField(); permissions = s.ListField(child=s.CharField(), required=False)
class SecretaryPatchIn(In):
    is_active = s.BooleanField(required=False); permissions = s.ListField(child=s.CharField(), required=False)
class RecoveryIssueIn(In):
    user_id = s.UUIDField()
class AdminCreateIn(In):
    full_name = s.CharField(max_length=120); phone = s.CharField(); password = s.CharField(); role = s.ChoiceField(choices=["admin", "super_admin"], required=False, default="admin")
class TeacherCreateIn(In):
    full_name = s.CharField(max_length=120); phone = s.CharField(); password = s.CharField(); tenant_name = s.CharField(required=False, allow_blank=True)

def _start_session(request, user, remember, ctx_req=None):
    ctxs = svc.contexts_for(user)
    if not ctxs: raise ApiError(403, "NO_ACCESS", "لا توجد صلاحيات مرتبطة بحسابك، تواصل مع المعلم")
    active = svc.choose_context(user, ctxs)
    token, exp = create_session(user.id, active, remember, ip_of(request), request.META.get("HTTP_USER_AGENT"))
    resp = Response({"user": {"id": str(user.id), "full_name": user.full_name, "phone": user.phone_e164}, "contexts": ctxs,
                     "active_context": active, "redirect": svc.HOME[active["role"]] if active else "/choose-context"})
    age = int((exp - __import__("django.utils.timezone", fromlist=["now"]).now()).total_seconds())
    set_cookie(resp, settings.SESSION_COOKIE_NAME, token, httponly=True, max_age=age)
    return resp

class Csrf(APIView):
    authentication_classes = []; permission_classes = [AllowAny]
    def get(self, request):
        tok = request.COOKIES.get(settings.CSRF_COOKIE_NAME) or secrets.token_urlsafe(24)
        r = Response({"csrf": tok}); set_cookie(r, settings.CSRF_COOKIE_NAME, tok, httponly=False, max_age=60 * 60 * 24 * 30); return r

class PublicPost(APIView):
    authentication_classes = []; permission_classes = [AllowAny]
    def initial(self, request, *a, **k):
        super().initial(request, *a, **k); enforce_csrf_public(request)

class Login(PublicPost):
    @extend_schema(request=LoginIn)
    def post(self, request):
        d = LoginIn(data=request.data); d.is_valid(raise_exception=True); v = d.validated_data
        ip = ip_of(request)
        hit(f"login:{ip}", 30, 60); hit(f"login:{v['phone']}:{ip}", 5, 60)           # per-IP and per-phone+IP
        u = svc.authenticate(v["phone"], v["password"], v.get("totp_code"), ip)
        return _start_session(request, u, v["remember"])

class RegisterTeacher(PublicPost):
    @extend_schema(request=RegisterIn)
    def post(self, request):
        d = RegisterIn(data=request.data); d.is_valid(raise_exception=True); v = d.validated_data
        hit(f"register:{ip_of(request)}", 10, 3600)
        from apps.platform_admin.services import registration_open
        if not registration_open(): raise ApiError(403, "REGISTRATION_CLOSED", "التسجيل مغلق مؤقتاً")
        u, t = svc.register_teacher(v["full_name"], v["phone"], v["password"], v.get("tenant_name"), ip=ip_of(request))
        return _start_session(request, u, False)

class Logout(APIView):
    def post(self, request):
        with connection.cursor() as c: c.execute("UPDATE auth_sessions SET revoked_at = now() WHERE id_hash = %s", [request.user.id_hash])
        r = Response({"ok": True}); r.delete_cookie(settings.SESSION_COOKIE_NAME, path="/"); return r

class Me(APIView):
    def get(self, request):
        u = User.objects.get(id=request.user.user_id); a = request.user.active_context
        return Response({"user": {"id": str(u.id), "full_name": u.full_name, "phone": u.phone_e164}, "contexts": svc.contexts_for(u), "active_context": a,
                         "redirect": svc.HOME[a["role"]] if a else "/choose-context"})

class Context(APIView):
    @extend_schema(request=ContextIn)
    def post(self, request):
        d = ContextIn(data=request.data); d.is_valid(raise_exception=True); v = d.validated_data
        u = User.objects.get(id=request.user.user_id)
        c = svc.choose_context(u, svc.contexts_for(u), v["role"], v.get("tenant_id"))
        import json
        with connection.cursor() as cur: cur.execute("UPDATE auth_sessions SET active_context = %s WHERE id_hash = %s", [__import__('psycopg.types.json',fromlist=['Jsonb']).Jsonb(c), request.user.id_hash])
        return Response({"active_context": c, "redirect": svc.HOME[c["role"]]})

class InvitePreview(APIView):
    authentication_classes = []; permission_classes = [AllowAny]
    def get(self, request, token):
        hit(f"invite:{ip_of(request)}", 30, 60); return Response(svc.preview_invite(token))

class AcceptInvite(APIView):
    authentication_classes = []; permission_classes = [AllowAny]
    @extend_schema(request=AcceptIn)
    def post(self, request):
        from core.auth import SessionCookieAuthentication
        enforce_csrf_public(request)
        hit(f"accept:{ip_of(request)}", 10, 60)
        d = AcceptIn(data=request.data); d.is_valid(raise_exception=True); v = d.validated_data
        cur = None
        if request.COOKIES.get(settings.SESSION_COOKIE_NAME):
            a = SessionCookieAuthentication().authenticate(request); cur = a[0] if a else None
        user = svc.accept_invite(v["token"], v.get("password") or None, cur, ip_of(request))
        return _start_session(request, user, False)

class ChangePassword(APIView):
    @extend_schema(request=PasswordIn)
    def post(self, request):
        d = PasswordIn(data=request.data); d.is_valid(raise_exception=True); v = d.validated_data
        svc.change_password(User.objects.get(id=request.user.user_id), v["old_password"], v["new_password"], request.user.id_hash)
        return Response({"ok": True})

class RecoverConfirm(PublicPost):
    @extend_schema(request=RecoverConfirmIn)
    def post(self, request):
        d = RecoverConfirmIn(data=request.data); d.is_valid(raise_exception=True); v = d.validated_data
        hit(f"recover:{ip_of(request)}", 10, 600); hit(f"recover:{v['phone']}", 5, 600)
        svc.confirm_recovery(v["phone"], v["code"], v["new_password"], ip_of(request)); return Response({"ok": True})

class Secretaries(APIView):
    permission_classes = [require("teacher")]
    def get(self, request): return Response(svc.list_secretaries(request.user.ctx_tenant))
    @extend_schema(request=SecretaryInviteIn)
    def post(self, request):
        d = SecretaryInviteIn(data=request.data); d.is_valid(raise_exception=True); v = d.validated_data
        u = User.objects.get(id=request.user.user_id)
        inv, token, res = svc.invite_secretary(request.user, request.user.ctx_tenant, v["full_name"], v["phone"], v.get("permissions"), ip_of(request))
        return Response({"invitation_id": str(inv.id), "expires_at": inv.expires_at, "invite_url": f"{settings.PUBLIC_WEB_URL}/accept-invite?token={token}",
                         "delivery": {"provider": res.provider, "sent": res.sent, "wa_link": res.wa_link}}, status=201)

class SecretaryDetail(APIView):
    permission_classes = [require("teacher")]
    @extend_schema(request=SecretaryPatchIn)
    def patch(self, request, membership_id):
        d = SecretaryPatchIn(data=request.data); d.is_valid(raise_exception=True); v = d.validated_data
        svc.update_secretary(request.user, request.user.ctx_tenant, membership_id, v.get("is_active"), v.get("permissions"), ip_of(request))
        return Response([x for x in svc.list_secretaries(request.user.ctx_tenant) if x["membership_id"] == str(membership_id)][0])

class ParentInvite(APIView):
    permission_classes = [require("teacher", "secretary")]
    def post(self, request, student_id):
        inv, token, res = svc.invite_parent(request.user, request.user.ctx_tenant, student_id, ip_of(request))
        return Response({"invitation_id": str(inv.id), "expires_at": inv.expires_at, "delivery": {"provider": res.provider, "sent": res.sent, "wa_link": res.wa_link}}, status=201)

class RecoveryCodes(APIView):
    permission_classes = [require("teacher", "admin", "super_admin")]
    @extend_schema(request=RecoveryIssueIn)
    def post(self, request):
        d = RecoveryIssueIn(data=request.data); d.is_valid(raise_exception=True)
        inv, code, res = svc.issue_recovery_code(request.user, request.user.ctx_role, request.user.ctx_tenant, d.validated_data["user_id"], ip_of(request))
        # the code itself is returned once so the issuer can read it out or send it; it is stored hashed
        return Response({"code": code, "expires_at": inv.expires_at, "delivery": {"provider": res.provider, "sent": res.sent, "wa_link": res.wa_link}}, status=201)

class AdminTeachers(APIView):
    permission_classes = [require("admin", "super_admin")]
    @extend_schema(request=TeacherCreateIn)
    def post(self, request):
        from apps.platform_admin.services import need
        need(request.user, "teachers.create")
        d = TeacherCreateIn(data=request.data); d.is_valid(raise_exception=True); v = d.validated_data
        u, t = svc.register_teacher(v["full_name"], v["phone"], v["password"], v.get("tenant_name"), created_by=request.user.user_id, ip=ip_of(request))
        return Response({"user_id": str(u.id), "tenant_id": str(t.id)}, status=201)

class SuperAdmins(APIView):
    permission_classes = [require("super_admin")]
    @extend_schema(request=AdminCreateIn)
    def post(self, request):
        d = AdminCreateIn(data=request.data); d.is_valid(raise_exception=True); v = d.validated_data
        from apps.platform_admin.services import create_admin_with_perms
        return Response(create_admin_with_perms(request.user, v["full_name"], v["phone"], v["password"], v["role"], request.data.get("permissions"), ip_of(request)), status=201)

class Dashboard(APIView):
    """Phase 2 placeholder: proves server-side role routing. Real dashboards arrive in later phases."""
    def get(self, request, role):
        if request.user.ctx_role != role.replace("-", "_"): raise ApiError(403, "FORBIDDEN", "ليس لديك صلاحية لهذا الإجراء")
        return Response({"role": request.user.ctx_role, "full_name": request.user.full_name})
