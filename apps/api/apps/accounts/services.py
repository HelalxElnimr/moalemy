"""Business logic for accounts. Views stay thin; every function here runs inside the request transaction."""
import secrets
from datetime import timedelta
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError, InvalidHashError
from django.conf import settings
from django.db import connection, IntegrityError
from django.utils import timezone
from core.audit import audit
from core.rls import tenant_scope
from core.crypto import sha256, encrypt, decrypt, new_totp_secret, totp_verify
from core.notify import send_whatsapp
from core.phone import normalize_egyptian_phone
from core.responses import ApiError
from apps.accounts.models import (User, Tenant, TenantMembership, SecretaryPermission, Invitation, ParentStudentLink, PlatformRoleAssignment)
from apps.students.models import Student

_ph = PasswordHasher(**settings.PASSWORD_HASHER_PARAMS)
SECRETARY_PERMS = {"groups.create", "students.edit", "prices.edit", "discounts.apply", "grades.view", "reports.view", "attendance.correct"}
HOME = {"teacher": "/teacher/dashboard", "secretary": "/secretary/dashboard", "parent": "/parent/dashboard", "admin": "/admin/dashboard", "super_admin": "/super-admin/dashboard"}

def phone_or_400(raw):
    p = normalize_egyptian_phone(raw)
    if not p: raise ApiError(400, "INVALID_PHONE", "رقم الهاتف غير صحيح، اكتب رقم موبايل مصري", {"phone": ["رقم موبايل مصري مطلوب"]})
    return p

COMMON = {"12345678", "123456789", "1234567890", "password", "11111111", "00000000", "qwertyui", "01012345678"}
def check_password(pw, phone=None):
    pw = pw or ""
    if len(pw) < 8: raise ApiError(400, "WEAK_PASSWORD", "كلمة المرور 8 أحرف على الأقل", {"password": ["8 أحرف على الأقل"]})
    low = pw.lower()
    if low in COMMON or (phone and phone.lstrip("+") in pw) or len(set(pw)) < 3:
        raise ApiError(400, "WEAK_PASSWORD", "كلمة المرور سهلة التخمين، اختر كلمة أقوى", {"password": ["كلمة مرور ضعيفة"]})

def hash_password(pw): return _ph.hash(pw)

def _new_user(name, phone, password, **extra):
    check_password(password, phone)
    try:
        return User.objects.create(full_name=name.strip(), phone_e164=phone, password_hash=hash_password(password), **extra)
    except IntegrityError:
        raise ApiError(409, "PHONE_TAKEN", "الرقم مسجل بالفعل")

# ---------------- registration ----------------
def register_teacher(name, phone_raw, password, tenant_name=None, *, created_by=None, ip=None):
    phone = phone_or_400(phone_raw)
    if not (name or "").strip(): raise ApiError(400, "VALIDATION_ERROR", "الاسم مطلوب", {"name": ["مطلوب"]})
    if User.objects.filter(phone_e164=phone).exists(): raise ApiError(409, "PHONE_TAKEN", "الرقم مسجل بالفعل")
    u = _new_user(name, phone, password)
    t = Tenant.objects.create(name=(tenant_name or name).strip(), owner_user=u)
    TenantMembership.objects.create(tenant=t, user=u, role="teacher", invited_by_id=created_by)
    audit("teacher.register" if not created_by else "admin.create_teacher", "tenant", t.id, actor_user_id=created_by or u.id, tenant_id=t.id, ip=ip)
    return u, t

# ---------------- contexts / login ----------------
def contexts_for(user):
    out = []
    for m in TenantMembership.objects.filter(user=user, is_active=True, tenant__status="active").select_related("tenant"):
        out.append({"role": m.role, "tenant_id": str(m.tenant_id), "tenant_name": m.tenant.name})
    for r in PlatformRoleAssignment.objects.filter(user=user): out.append({"role": r.role, "tenant_id": None, "tenant_name": None})
    if ParentStudentLink.objects.filter(parent_user=user, status="verified").exists(): out.append({"role": "parent", "tenant_id": None, "tenant_name": None})
    return out

def authenticate(phone_raw, password, totp_code=None, ip=None):
    """Uniform failure message for unknown phone and wrong password. Locks after 10 consecutive failures for 15 min."""
    phone = normalize_egyptian_phone(phone_raw)
    bad = ApiError(401, "INVALID_CREDENTIALS", "رقم الهاتف أو كلمة المرور غير صحيحة")
    u = User.objects.filter(phone_e164=phone).first() if phone else None
    if not u:
        try: _ph.verify(_DUMMY, password or "x")      # keep timing similar
        except Exception: pass
        raise bad
    if u.locked_until and u.locked_until > timezone.now():
        raise ApiError(429, "ACCOUNT_LOCKED", "تم إيقاف المحاولات مؤقتاً، حاول بعد قليل")
    try:
        _ph.verify(u.password_hash, password or "")
    except (VerifyMismatchError, InvalidHashError):
        u.failed_logins += 1
        if u.failed_logins >= 10: u.locked_until = timezone.now() + timedelta(minutes=15); u.failed_logins = 0
        u.save(update_fields=["failed_logins", "locked_until"])
        audit("auth.login_failed", "user", u.id, actor_user_id=u.id, ip=ip)
        raise bad
    if not u.is_active: raise ApiError(403, "ACCOUNT_DISABLED", "الحساب موقوف، تواصل مع الدعم")
    if PlatformRoleAssignment.objects.filter(user=u).exists():
        if not u.totp_secret_enc or not totp_verify(decrypt(u.totp_secret_enc).decode(), totp_code):
            raise ApiError(401, "TOTP_REQUIRED", "أدخل كود التحقق الثنائي", {"totp_code": ["مطلوب"]})
    u.failed_logins = 0; u.locked_until = None
    if _ph.check_needs_rehash(u.password_hash): u.password_hash = hash_password(password)
    u.save(update_fields=["failed_logins", "locked_until", "password_hash"])
    return u
_DUMMY = _ph.hash("dummy-password-for-timing")

def choose_context(user, ctxs, role=None, tenant_id=None):
    if role is None:
        return ctxs[0] if len(ctxs) == 1 else None
    for c in ctxs:
        if c["role"] == role and (c["tenant_id"] or None) == (str(tenant_id) if tenant_id else None): return c
    raise ApiError(403, "CONTEXT_NOT_ALLOWED", "هذا السياق غير متاح لحسابك")

def revoke_sessions(user_id, *, tenant_id=None, role=None, except_hash=None):
    q, p = "UPDATE auth_sessions SET revoked_at = now() WHERE user_id = %s AND revoked_at IS NULL", [user_id]
    if tenant_id: q += " AND active_context->>'tenant_id' = %s"; p.append(str(tenant_id))
    if role: q += " AND active_context->>'role' = %s"; p.append(role)
    if except_hash: q += " AND id_hash <> %s"; p.append(except_hash)
    with connection.cursor() as c: c.execute(q, p)

def change_password(user, old, new, current_hash):
    try: _ph.verify(user.password_hash, old or "")
    except Exception: raise ApiError(400, "WRONG_PASSWORD", "كلمة المرور الحالية غير صحيحة")
    check_password(new, user.phone_e164)
    user.password_hash = hash_password(new); user.save(update_fields=["password_hash"])
    revoke_sessions(user.id, except_hash=current_hash)
    audit("auth.password_changed", "user", user.id, actor_user_id=user.id)

# ---------------- invitations (secretary / parent / recovery) ----------------
def _issue(kind, tenant, phone, created_by, name=None, student_id=None, hours=None):
    token = secrets.token_urlsafe(24) if kind != "recovery" else "".join(secrets.choice("23456789ABCDEFGHJKMNPQRSTUVWXYZ") for _ in range(8))
    Invitation.objects.filter(kind=kind, phone_e164=phone, student_id=student_id, used_at__isnull=True, tenant=tenant).update(used_at=timezone.now())  # supersede
    inv = Invitation.objects.create(tenant=tenant, kind=kind, invitee_name=name, phone_e164=phone, student_id=student_id, token_hash=sha256(token),
                                    expires_at=timezone.now() + (timedelta(hours=hours) if hours else timedelta(days=settings.INVITE_DAYS)), created_by_id=created_by)
    return inv, token

def invite_secretary(teacher_user, tenant_id, name, phone_raw, permissions, ip=None):
    phone = phone_or_400(phone_raw)
    perms = set(permissions or [])
    if not perms <= SECRETARY_PERMS: raise ApiError(400, "VALIDATION_ERROR", "صلاحية غير معروفة", {"permissions": ["غير معروفة"]})
    tenant = Tenant.objects.get(id=tenant_id)
    existing = User.objects.filter(phone_e164=phone).first()
    if existing and TenantMembership.objects.filter(tenant=tenant, user=existing).exists(): raise ApiError(409, "ALREADY_MEMBER", "هذا الرقم عضو بالفعل في فريقك")
    inv, token = _issue("secretary", tenant, phone, teacher_user.id, name=name)
    inv.permissions = sorted(perms); inv.save(update_fields=["permissions"])
    url = f"{settings.PUBLIC_WEB_URL}/accept-invite?token={token}"
    res = send_whatsapp("invite_secretary", phone, {"name": name, "teacher": tenant.name, "url": url, "days": settings.INVITE_DAYS})
    audit("secretary.invite", "invitation", inv.id, actor_user_id=teacher_user.id, actor_role="teacher", tenant_id=tenant.id, after={"phone_suffix": phone[-4:], "permissions": sorted(perms)}, ip=ip)
    return inv, token, res

def invite_parent(user, tenant_id, student_id, ip=None):
    st = Student.objects.filter(id=student_id, tenant_id=tenant_id).first()
    if not st: raise ApiError(404, "NOT_FOUND", "غير موجود")
    tenant = Tenant.objects.get(id=tenant_id)
    inv, token = _issue("parent", tenant, st.parent_phone_e164, user.id, name=st.full_name, student_id=st.id)
    url = f"{settings.PUBLIC_WEB_URL}/accept-invite?token={token}"
    res = send_whatsapp("invite_parent", st.parent_phone_e164, {"student": st.full_name, "teacher": tenant.name, "url": url, "days": settings.INVITE_DAYS})
    audit("parent.invite", "invitation", inv.id, actor_user_id=user.id, tenant_id=tenant.id, after={"student_id": str(st.id)}, ip=ip)
    return inv, token, res

def _live_invite(token):
    inv = Invitation.objects.filter(token_hash=sha256(token or ""), used_at__isnull=True, expires_at__gt=timezone.now()).exclude(kind="recovery").select_related("tenant").first()
    if not inv: raise ApiError(404, "INVITE_INVALID", "الدعوة غير صالحة أو منتهية")
    return inv

def preview_invite(token):
    inv = _live_invite(token)
    return {"kind": inv.kind, "tenant_name": inv.tenant.name, "invitee_name": inv.invitee_name, "phone_suffix": inv.phone_e164[-4:],
            "account_exists": User.objects.filter(phone_e164=inv.phone_e164).exists()}

def accept_invite(token, password=None, current_user=None, ip=None):
    """New phone -> creates the account (password required). Existing phone -> caller must already be logged in as that phone."""
    inv = _live_invite(token)
    user = User.objects.filter(phone_e164=inv.phone_e164).first()
    if user is None:
        if not password: raise ApiError(400, "VALIDATION_ERROR", "كلمة المرور مطلوبة", {"password": ["مطلوبة"]})
        user = _new_user(inv.invitee_name if inv.kind == "secretary" else (inv_parent_name(inv)), inv.phone_e164, password, phone_verified_at=timezone.now())
    elif not current_user or str(current_user.user_id) != str(user.id):
        raise ApiError(409, "LOGIN_REQUIRED", "الرقم مسجل بالفعل، سجّل الدخول بنفس الرقم ثم افتح الرابط مرة أخرى")
    if inv.kind == "secretary":
        if TenantMembership.objects.filter(user=user, tenant=inv.tenant).exists(): raise ApiError(409, "ALREADY_MEMBER", "الحساب عضو بالفعل")
        m = TenantMembership.objects.create(tenant=inv.tenant, user=user, role="secretary", invited_by_id=inv.created_by_id)
        for p in inv.permissions: SecretaryPermission.objects.create(membership=m, permission=p)
    else:
        with tenant_scope(inv.tenant_id):    # the one-time invite token proved the tenant; open only that tenant for the match
            st = Student.objects.filter(id=inv.student_id, tenant_id=inv.tenant_id, parent_phone_e164=inv.phone_e164).first()
            if not st: raise ApiError(409, "RELATION_NOT_VERIFIED", "رقم ولي الأمر لا يطابق بيانات الطالب")
            # also link every other student of this tenant registered with the same parent phone (siblings)
            for s in Student.objects.filter(tenant_id=inv.tenant_id, parent_phone_e164=inv.phone_e164):
                ParentStudentLink.objects.get_or_create(parent_user=user, student_id=s.id, defaults=dict(tenant=inv.tenant, status="verified", verified_by_invitation=inv, verified_at=timezone.now()))
    inv.used_at = timezone.now(); inv.save(update_fields=["used_at"])
    audit("invite.accepted", "invitation", inv.id, actor_user_id=user.id, tenant_id=inv.tenant_id, after={"kind": inv.kind}, ip=ip)
    return user

def inv_parent_name(inv):
    st = Student.objects.filter(id=inv.student_id).first()
    return "ولي أمر " + (st.full_name if st else "")

# ---------------- secretaries ----------------
def update_secretary(teacher_user, tenant_id, membership_id, is_active=None, permissions=None, ip=None):
    m = TenantMembership.objects.filter(id=membership_id, tenant_id=tenant_id, role="secretary").first()
    if not m: raise ApiError(404, "NOT_FOUND", "غير موجود")
    if permissions is not None:
        ps = set(permissions)
        if not ps <= SECRETARY_PERMS: raise ApiError(400, "VALIDATION_ERROR", "صلاحية غير معروفة", {"permissions": ["غير معروفة"]})
        SecretaryPermission.objects.filter(membership=m).delete()
        for p in sorted(ps): SecretaryPermission.objects.create(membership=m, permission=p)
        audit("secretary.permissions", "membership", m.id, actor_user_id=teacher_user.id, actor_role="teacher", tenant_id=tenant_id, after={"permissions": sorted(ps)}, ip=ip)
    if is_active is not None and is_active != m.is_active:
        m.is_active = is_active; m.save(update_fields=["is_active"])
        if not is_active: revoke_sessions(m.user_id, tenant_id=tenant_id, role="secretary")
        audit("secretary.enable" if is_active else "secretary.disable", "membership", m.id, actor_user_id=teacher_user.id, actor_role="teacher", tenant_id=tenant_id, ip=ip)
    return m

def list_secretaries(tenant_id):
    out = []
    for m in TenantMembership.objects.filter(tenant_id=tenant_id, role="secretary").select_related("user"):
        out.append({"membership_id": str(m.id), "user_id": str(m.user_id), "full_name": m.user.full_name, "phone": m.user.phone_e164, "is_active": m.is_active,
                    "permissions": sorted(SecretaryPermission.objects.filter(membership=m).values_list("permission", flat=True))})
    return out

# ---------------- recovery ----------------
def issue_recovery_code(issuer, issuer_role, tenant_id, target_user_id, ip=None):
    """Teacher: only for secretaries/parents of their own tenant. Admin: any non-platform account (teachers included)."""
    target = User.objects.filter(id=target_user_id).first()
    if not target: raise ApiError(404, "NOT_FOUND", "غير موجود")
    if PlatformRoleAssignment.objects.filter(user=target).exists(): raise ApiError(403, "FORBIDDEN", "ليس لديك صلاحية لهذا الإجراء")
    if issuer_role == "teacher":
        ok = TenantMembership.objects.filter(tenant_id=tenant_id, user=target, role="secretary").exists() or \
             ParentStudentLink.objects.filter(tenant_id=tenant_id, parent_user=target, status="verified").exists()
        if not ok: raise ApiError(404, "NOT_FOUND", "غير موجود")      # 404: do not reveal accounts outside the tenant
        tenant = Tenant.objects.get(id=tenant_id)
    else: tenant = None
    inv, code = _issue("recovery", tenant, target.phone_e164, issuer.user_id, hours=settings.RECOVERY_CODE_HOURS)
    res = send_whatsapp("recovery_code", target.phone_e164, {"code": code, "hours": settings.RECOVERY_CODE_HOURS})
    audit("recovery.issue", "user", target.id, actor_user_id=issuer.user_id, actor_role=issuer_role, tenant_id=tenant.id if tenant else None, ip=ip)
    return inv, code, res

def confirm_recovery(phone_raw, code, new_password, ip=None):
    phone = phone_or_400(phone_raw)
    inv = Invitation.objects.filter(kind="recovery", phone_e164=phone, token_hash=sha256((code or "").strip().upper()), used_at__isnull=True, expires_at__gt=timezone.now()).first()
    if not inv: raise ApiError(400, "CODE_INVALID", "الكود غير صحيح أو منتهي")
    u = User.objects.get(phone_e164=phone)
    check_password(new_password, phone)
    u.password_hash = hash_password(new_password); u.failed_logins = 0; u.locked_until = None; u.save(update_fields=["password_hash", "failed_logins", "locked_until"])
    inv.used_at = timezone.now(); inv.save(update_fields=["used_at"])
    revoke_sessions(u.id)
    audit("recovery.used", "user", u.id, actor_user_id=u.id, ip=ip)

# ---------------- platform accounts ----------------
def create_admin(creator, name, phone_raw, password, role="admin", ip=None):
    phone = phone_or_400(phone_raw)
    if role not in ("admin", "super_admin"): raise ApiError(400, "VALIDATION_ERROR", "دور غير صحيح")
    u = _new_user(name, phone, password, phone_verified_at=timezone.now())
    secret = new_totp_secret(); u.totp_secret_enc = encrypt(secret.encode()); u.save(update_fields=["totp_secret_enc"])
    PlatformRoleAssignment.objects.create(user=u, role=role, granted_by_id=creator)
    audit("superadmin.create_admin", "user", u.id, actor_user_id=creator, actor_role="super_admin", after={"role": role}, ip=ip)
    return u, f"otpauth://totp/Moalemy:{phone}?secret={secret}&issuer=Moalemy"
