"""Outbound WhatsApp messages (invites, recovery codes). One interface, two providers.

wa_me      : builds a prefilled https://wa.me/<recipient>?text=... link. Nothing is sent by the server; a person
             (teacher/admin) opens the link in THEIR OWN WhatsApp and presses send. The sender is that person's number,
             not the business number. Works today with no Meta setup.
cloud_api  : the server sends approved template messages from the business number via the WhatsApp Cloud API.
             Needs the Meta setup listed in docs/WHATSAPP_SETUP.md.
Callers always get a NotifyResult and must show the truth: sent=False means the user still has to press send.
"""
import json, urllib.request, urllib.error
from dataclasses import dataclass
from urllib.parse import quote
from django.conf import settings
from core.phone import wa_me_number

@dataclass
class NotifyResult:
    provider: str
    sent: bool                 # True only when the provider accepted the message for delivery
    wa_link: str | None = None # set by wa_me; teacher must open and press send
    provider_message_id: str | None = None
    error: str | None = None

def _text(kind, params):
    if kind == "invite_secretary":
        return f"أهلاً {params['name']}، {params['teacher']} دعاك للانضمام كسكرتير على منصة مُعلّمي. افتح الرابط وأنشئ كلمة المرور (صالح {params['days']} أيام): {params['url']}"
    if kind == "invite_parent":
        return f"مرحباً بحضرتك، تمت إضافة {params['student']} عند {params['teacher']} على منصة مُعلّمي. افتح الرابط لإنشاء حسابك ومتابعة الحضور والدرجات والمدفوعات (صالح {params['days']} أيام): {params['url']}"
    if kind == "recovery_code":
        return f"كود استرجاع كلمة المرور على مُعلّمي: {params['code']} (صالح {params['hours']} ساعة). لا تشاركه مع أحد."
    raise ValueError(kind)

# order of body parameters per template (must match the template text approved by Meta)
TEMPLATE_PARAMS = {"invite_secretary": ["name", "teacher", "url", "days"], "invite_parent": ["student", "teacher", "url", "days"], "recovery_code": ["code"]}   # recovery_code is a Meta AUTHENTICATION template (fixed body, copy-code button)

class WaMeProvider:
    name = "wa_me"
    def send(self, kind, to_e164, params):
        return NotifyResult("wa_me", False, wa_link=f"https://wa.me/{wa_me_number(to_e164)}?text={quote(_text(kind, params))}")

class CloudApiProvider:
    name = "cloud_api"
    def __init__(self, opener=None): self._open = opener or urllib.request.urlopen
    def send(self, kind, to_e164, params):
        s = settings
        comps = [{"type": "body", "parameters": [{"type": "text", "text": str(params[k])} for k in TEMPLATE_PARAMS[kind]]}]
        if kind == "recovery_code":   # authentication templates need the code again in the copy-code button (Meta docs)
            comps.append({"type": "button", "sub_type": "url", "index": "0", "parameters": [{"type": "text", "text": str(params["code"])}]})
        return self.send_raw_template(to_e164, s.WHATSAPP_TEMPLATES[kind], s.WHATSAPP_TEMPLATE_LANG, comps)
    def send_raw_template(self, to_e164, template_name, lang, components=None):
        """Any already-approved template by name (e.g. Meta's pre-approved hello_world on the test number)."""
        s = settings
        if not (s.WHATSAPP_PHONE_NUMBER_ID and s.WHATSAPP_ACCESS_TOKEN):
            return NotifyResult("cloud_api", False, error="WHATSAPP_NOT_CONFIGURED")
        tpl = {"name": template_name, "language": {"code": lang}}
        if components is not None: tpl["components"] = components
        body = {"messaging_product": "whatsapp", "to": wa_me_number(to_e164), "type": "template", "template": tpl}
        req = urllib.request.Request(f"https://graph.facebook.com/{s.WHATSAPP_API_VERSION}/{s.WHATSAPP_PHONE_NUMBER_ID}/messages",
                                     data=json.dumps(body).encode(), method="POST",
                                     headers={"Authorization": f"Bearer {s.WHATSAPP_ACCESS_TOKEN}", "Content-Type": "application/json"})
        try:
            with self._open(req, timeout=10) as r:
                data = json.loads(r.read())
            mid = (data.get("messages") or [{}])[0].get("id")
            return NotifyResult("cloud_api", bool(mid), provider_message_id=mid, error=None if mid else "NO_MESSAGE_ID")
        except urllib.error.HTTPError as e:
            try: code = (json.loads(e.read()).get("error") or {}).get("code")   # Meta error code only, never the body
            except Exception: code = None
            return NotifyResult("cloud_api", False, error=f"HTTP_{e.code}" + (f"_META_{code}" if code else ""))
        except Exception as e:
            return NotifyResult("cloud_api", False, error=type(e).__name__)

def get_provider():
    return CloudApiProvider() if settings.WHATSAPP_PROVIDER == "cloud_api" else WaMeProvider()

def send_whatsapp(kind, to_e164, params):
    """Cloud API failure falls back to a wa.me link so the teacher is never stuck; sent stays False in that case."""
    p = get_provider()
    r = p.send(kind, to_e164, params)
    if p.name == "cloud_api" and not r.sent:
        fb = WaMeProvider().send(kind, to_e164, params)
        r.wa_link = fb.wa_link
    return r
