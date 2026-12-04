import hmac, secrets
from datetime import timedelta
from django.conf import settings
from django.db import connection
from django.utils import timezone
from rest_framework.authentication import BaseAuthentication
from rest_framework.permissions import BasePermission
from core.responses import ApiError
from core.crypto import sha256

class AuthSession:
    """Resolved server-side session. Not a Django auth user: we use our own tables."""
    is_authenticated = True
    def __init__(self, row): self.__dict__.update(row)
    @property
    def id(self): return self.user_id
    @property
    def ctx_role(self): return (self.active_context or {}).get("role")
    @property
    def ctx_tenant(self): return (self.active_context or {}).get("tenant_id")

def _set_rls(session):
    with connection.cursor() as c:
        c.execute("SELECT set_config('app.user_id', %s, true), set_config('app.tenant_id', %s, true)",
                  [str(session.user_id), str(session.ctx_tenant or "")])

def _restrict_role():
    """Every request (also anonymous ones) runs as the restricted app role inside the request transaction, so row level security applies."""
    role = getattr(settings, "RLS_APP_ROLE", "")
    if not role: return
    with connection.cursor() as c:
        c.execute("SELECT current_user"); 
        if c.fetchone()[0] != role: c.execute(f'SET LOCAL ROLE "{role}"')
        c.execute("SELECT set_config('app.tenant_id','',true), set_config('app.user_id','',true)")

class SessionCookieAuthentication(BaseAuthentication):
    def authenticate(self, request):
        _restrict_role()
        raw = request.COOKIES.get(settings.SESSION_COOKIE_NAME)
        if not raw: return None
        with connection.cursor() as c:
            c.execute("""SELECT s.id_hash, s.user_id, s.active_context, u.full_name, u.phone_e164, u.is_active
                         FROM auth_sessions s JOIN users u ON u.id = s.user_id
                         WHERE s.id_hash = %s AND s.revoked_at IS NULL AND s.expires_at > now()""", [sha256(raw)])
            r = c.fetchone()
        if not r or not r[5]: return None
        sess = AuthSession({"id_hash": bytes(r[0]), "user_id": r[1], "active_context": (__import__("json").loads(r[2]) if isinstance(r[2], str) else r[2]), "full_name": r[3], "phone": r[4]})
        _enforce_csrf(request)
        _set_rls(sess)
        return (sess, None)

SAFE = {"GET", "HEAD", "OPTIONS"}
def _enforce_csrf(request):
    if request.method in SAFE: return
    c, h = request.COOKIES.get(settings.CSRF_COOKIE_NAME), request.headers.get("X-CSRF-Token")
    if not c or not h or not hmac.compare_digest(c, h):
        raise ApiError(403, "CSRF_FAILED", "انتهت صلاحية الصفحة، حدّثها وحاول مرة أخرى")

def enforce_csrf_public(request):
    """Login/register/recover also use double-submit so they cannot be cross-site posted."""
    _enforce_csrf(request)

def set_cookie(response, name, value, *, httponly, max_age):
    response.set_cookie(name, value, max_age=max_age, httponly=httponly, secure=settings.COOKIE_SECURE, samesite="Lax", path="/")

def create_session(user_id, active_context, remember, ip, ua):
    token = secrets.token_urlsafe(32)
    exp = timezone.now() + (timedelta(days=settings.SESSION_REMEMBER_DAYS) if remember else timedelta(hours=settings.SESSION_HOURS))
    from psycopg.types.json import Jsonb
    with connection.cursor() as c:
        c.execute("INSERT INTO auth_sessions(id_hash,user_id,active_context,remember,ip,user_agent,expires_at) VALUES (%s,%s,%s,%s,%s,%s,%s)",
                  [sha256(token), user_id, Jsonb(active_context) if active_context else None, remember, ip, (ua or "")[:300], exp])
    return token, exp

def require(*roles):
    """Permission class factory: active context role must be one of roles (checked on the server for every request)."""
    class P(BasePermission):
        def has_permission(self, request, view):
            return bool(request.user and getattr(request.user, "is_authenticated", False) and request.user.ctx_role in roles)
    return P
