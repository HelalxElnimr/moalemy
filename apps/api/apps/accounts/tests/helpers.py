import json, re, uuid
from django.core.cache import cache
from django.db import connection
from django.test import Client, TestCase
from apps.accounts import services as svc
from apps.accounts.models import User, Tenant, TenantMembership
from apps.students.models import Student

API = "/api/v1/"
PW = "Str0ng-Pass!"
class Api:
    """Browser-like client: keeps cookies, primes CSRF, returns (status, json)."""
    def __init__(self):
        self.c = Client(); self.csrf = self.c.get(API + "auth/csrf").json()["data"]["csrf"]
    def _h(self): return {"HTTP_X_CSRF_TOKEN": self.csrf}
    def post(self, path, body=None, csrf=True):
        r = self.c.post(API + path, json.dumps(body or {}), content_type="application/json", **(self._h() if csrf else {})); return r.status_code, r.json()
    def patch(self, path, body):
        r = self.c.patch(API + path, json.dumps(body), content_type="application/json", **self._h()); return r.status_code, r.json()
    def put(self, path, body):
        r = self.c.put(API + path, json.dumps(body), content_type="application/json", **self._h()); return r.status_code, r.json()
    def delete(self, path):
        r = self.c.delete(API + path, **self._h()); return r.status_code, r.json()
    def get(self, path):
        r = self.c.get(API + path); return r.status_code, r.json()
    def login(self, phone, pw=PW, **kw): return self.post("auth/login", {"phone": phone, "password": pw, **kw})

def err(j): return j["error"]["code"]
def data(j): return j["data"]

class Base(TestCase):
    def setUp(self): cache.clear()
    def teacher(self, phone="01011111111", name="أ. محمد"):
        u, t = svc.register_teacher(name, phone, PW); return u, t
    def student(self, tenant, creator, name="خالد", parent="01033333333", code="ST-1001"):
        from django.db import connection
        with connection.cursor() as c: c.execute("RESET ROLE")      # fixtures are set up as owner; requests run as the restricted role
        return Student.objects.create(tenant_id=tenant.id, code=code, full_name=name, parent_phone_e164=svc.phone_or_400(parent), created_by=creator.id)
    def api_login(self, phone, pw=PW, **kw):
        a = Api(); s, j = a.login(phone, pw, **kw); assert s == 200, (s, j); return a, data(j)
    def token_from_url(self, url): return re.search(r"token=([\w\-]+)", url).group(1)
