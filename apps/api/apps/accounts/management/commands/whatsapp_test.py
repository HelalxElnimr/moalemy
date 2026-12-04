"""Send ONE recovery-code template to a number you own, to prove the Cloud API setup works.
Usage: python manage.py whatsapp_test +20101xxxxxxx   (uses env vars; prints only the outcome, never the token)"""
from django.core.management.base import BaseCommand
from django.conf import settings
from core import notify
from core.phone import normalize_egyptian_phone

class Command(BaseCommand):
    help = "Send one test template via the configured provider to a number you own."
    def add_arguments(self, p):
        p.add_argument("phone")
        p.add_argument("--hello-world", action="store_true",
                       help="Send Meta's pre-approved hello_world template (en_US). Works on the test number immediately, before any custom template is approved.")
    def handle(self, *a, **o):
        to = normalize_egyptian_phone(o["phone"])
        if settings.WHATSAPP_PROVIDER != "cloud_api":
            self.stdout.write("WHATSAPP_PROVIDER is not cloud_api; nothing sent."); return
        if o["hello_world"]:
            r = notify.CloudApiProvider().send_raw_template(to, "hello_world", "en_US")
        else:
            r = notify.CloudApiProvider().send("recovery_code", to, {"code": "123456", "hours": 1})
        self.stdout.write(f"sent={r.sent} id={r.provider_message_id} error={r.error}")
