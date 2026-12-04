import os
from pathlib import Path
BASE_DIR = Path(__file__).resolve().parent.parent
ENV = os.environ.get("MOALEMY_ENV", "dev")          # dev | prod
DEBUG = ENV == "dev"
SECRET_KEY = os.environ.get("SECRET_KEY") or ("dev-only-secret" if DEBUG else None)
if not SECRET_KEY: raise RuntimeError("SECRET_KEY is required in prod")
ALLOWED_HOSTS = os.environ.get("ALLOWED_HOSTS", "localhost,127.0.0.1,testserver").split(",")
INSTALLED_APPS = ["django.contrib.postgres", "django.contrib.staticfiles", "rest_framework", "drf_spectacular", "apps.accounts", "apps.students", "apps.attendance", "apps.finance", "apps.exams", "apps.platform_admin"]
MIDDLEWARE = ["django.middleware.security.SecurityMiddleware", "django.middleware.common.CommonMiddleware"]
ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"
STATIC_URL = "/static/"; STATIC_ROOT = BASE_DIR / "staticfiles"   # API only; present so serverless hosts can run collectstatic
TEMPLATES = []
DATABASES = {"default": {
    "ENGINE": "django.db.backends.postgresql",
    "NAME": os.environ.get("DB_NAME", "moalemy"), "USER": os.environ.get("DB_USER", "postgres"),
    "PASSWORD": os.environ.get("DB_PASSWORD", ""), "HOST": os.environ.get("DB_HOST", ""), "PORT": os.environ.get("DB_PORT", ""),
    "ATOMIC_REQUESTS": True,
    "CONN_MAX_AGE": int(os.environ.get("DB_CONN_MAX_AGE", "60")),
    "DISABLE_SERVER_SIDE_CURSORS": os.environ.get("DB_POOLER_TRANSACTION_MODE", "0") == "1",   # needed behind a transaction-mode pooler
    "OPTIONS": ({"prepare_threshold": None} if os.environ.get("DB_POOLER_TRANSACTION_MODE", "0") == "1" else {}) | ({"sslmode": os.environ["DB_SSLMODE"]} if os.environ.get("DB_SSLMODE") else {}) | ({"options": f"-c search_path={os.environ['DB_SCHEMA']}"} if os.environ.get("DB_SCHEMA") else {}),
}}
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
USE_TZ = True; TIME_ZONE = "UTC"
if os.environ.get("REDIS_URL"):      # rate limits / lockouts must be shared by all workers: Redis in prod
    CACHES = {"default": {"BACKEND": "django.core.cache.backends.redis.RedisCache", "LOCATION": os.environ["REDIS_URL"]}}
else:
    CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": ["core.auth.SessionCookieAuthentication"],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_RENDERER_CLASSES": ["core.responses.EnvelopeRenderer"],
    "EXCEPTION_HANDLER": "core.responses.exception_handler",
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "UNAUTHENTICATED_USER": None,
}
SPECTACULAR_SETTINGS = {"TITLE": "Moalemy API", "VERSION": "1.0.0", "SERVE_INCLUDE_SCHEMA": False}
COOKIE_SECURE = ENV == "prod"
SESSION_COOKIE_NAME = "mq_session"; CSRF_COOKIE_NAME = "mq_csrf"
SESSION_HOURS = 12; SESSION_REMEMBER_DAYS = 30
INVITE_DAYS = 7; RECOVERY_CODE_HOURS = 24
PUBLIC_WEB_URL = os.environ.get("PUBLIC_WEB_URL", "http://localhost:3000")
FIELD_ENCRYPTION_KEY = os.environ.get("FIELD_ENCRYPTION_KEY")   # Fernet key, required for admin TOTP in prod
PASSWORD_HASHER_PARAMS = {"time_cost": 2, "memory_cost": 19456, "parallelism": 1}
if ENV == "prod":
    SECURE_SSL_REDIRECT = True; SECURE_HSTS_SECONDS = 31536000; SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

# ---- WhatsApp delivery (pluggable). Nothing secret is hardcoded; all values come from the environment. ----
WHATSAPP_PROVIDER = os.environ.get("WHATSAPP_PROVIDER", "wa_me")      # wa_me | cloud_api
WHATSAPP_SENDER = os.environ.get("WHATSAPP_SENDER", "")               # business number shown to users, e.g. +20104xxxxxxx
WHATSAPP_API_VERSION = os.environ.get("WHATSAPP_API_VERSION", "v21.0")
WHATSAPP_PHONE_NUMBER_ID = os.environ.get("WHATSAPP_PHONE_NUMBER_ID", "")   # cloud_api only
WHATSAPP_ACCESS_TOKEN = os.environ.get("WHATSAPP_ACCESS_TOKEN", "")         # cloud_api only (system user token)
WHATSAPP_TEMPLATE_LANG = os.environ.get("WHATSAPP_TEMPLATE_LANG", "ar")
WHATSAPP_TEMPLATES = {   # template names approved in Meta Business Manager (utility category)
    "invite_secretary": os.environ.get("WA_TPL_INVITE_SECRETARY", "moalemy_invite_secretary"),
    "invite_parent": os.environ.get("WA_TPL_INVITE_PARENT", "moalemy_invite_parent"),
    "recovery_code": os.environ.get("WA_TPL_RECOVERY_CODE", "moalemy_recovery_code"),
}

RLS_APP_ROLE = os.environ.get("RLS_APP_ROLE", "moalemy_app")     # "" disables (never in prod)

SECURE_CONTENT_TYPE_NOSNIFF = True; SECURE_REFERRER_POLICY = "same-origin"
if ENV == "prod":
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
    SESSION_COOKIE_SECURE = CSRF_COOKIE_SECURE = True
    _problems = []
    if not os.environ.get("ALLOWED_HOSTS") or "*" in ALLOWED_HOSTS: _problems.append("ALLOWED_HOSTS must be an explicit list")
    if len(SECRET_KEY or "") < 50: _problems.append("SECRET_KEY must be at least 50 random characters")
    if not FIELD_ENCRYPTION_KEY: _problems.append("FIELD_ENCRYPTION_KEY is required")
    if not RLS_APP_ROLE: _problems.append("RLS_APP_ROLE must be set (row level security must run in prod)")
    if not PUBLIC_WEB_URL.startswith("https://"): _problems.append("PUBLIC_WEB_URL must be https")
    if not os.environ.get("REDIS_URL"): _problems.append("REDIS_URL is required (shared rate limits across workers)")
    if _problems: raise RuntimeError("Unsafe production configuration: " + "; ".join(_problems))
