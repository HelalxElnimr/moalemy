import getpass
from django.core.management.base import BaseCommand
from django.db import transaction
from apps.accounts import services as svc
from apps.accounts.models import User, PlatformRoleAssignment
class Command(BaseCommand):
    help = "Bootstrap the first super admin (not possible through the API). Password via MOALEMY_SA_PASSWORD or prompt."
    def add_arguments(self, p): p.add_argument("--phone", required=True); p.add_argument("--name", required=True)
    @transaction.atomic
    def handle(self, *a, **o):
        import os
        if PlatformRoleAssignment.objects.filter(role="super_admin").exists(): raise SystemExit("A super admin already exists.")
        pw = os.environ.get("MOALEMY_SA_PASSWORD") or getpass.getpass("Password: ")
        phone = svc.phone_or_400(o["phone"])
        creator = None
        u = svc._new_user(o["name"], phone, pw)
        from core.crypto import new_totp_secret, encrypt
        sec = new_totp_secret(); u.totp_secret_enc = encrypt(sec.encode()); u.save(update_fields=["totp_secret_enc"])
        PlatformRoleAssignment.objects.create(user=u, role="super_admin", granted_by=u)
        self.stdout.write(f"Super admin created. Add to your authenticator (shown once): otpauth://totp/Moalemy:{phone}?secret={sec}&issuer=Moalemy")
