import base64, hashlib, hmac, os, struct, time
from django.conf import settings
from cryptography.fernet import Fernet

def _fernet():
    key = settings.FIELD_ENCRYPTION_KEY
    if not key:
        if settings.ENV == "prod": raise RuntimeError("FIELD_ENCRYPTION_KEY required")
        key = base64.urlsafe_b64encode(hashlib.sha256(settings.SECRET_KEY.encode()).digest())
    return Fernet(key)
def encrypt(b: bytes) -> bytes: return _fernet().encrypt(b)
def decrypt(b: bytes) -> bytes: return _fernet().decrypt(bytes(b))
def sha256(s: str) -> bytes: return hashlib.sha256(s.encode()).digest()

# RFC 6238 TOTP (SHA1, 6 digits, 30s)
def new_totp_secret() -> str: return base64.b32encode(os.urandom(20)).decode().rstrip("=")
def _hotp(secret, counter):
    k = base64.b32decode(secret + "=" * (-len(secret) % 8))
    h = hmac.new(k, struct.pack(">Q", counter), hashlib.sha1).digest()
    o = h[-1] & 0xF
    return str((struct.unpack(">I", h[o:o+4])[0] & 0x7FFFFFFF) % 10**6).zfill(6)
def totp_now(secret, at=None): return _hotp(secret, int((at or time.time()) // 30))
def totp_verify(secret, code, window=1):
    code = str(code or "").strip(); t = int(time.time() // 30)
    return any(hmac.compare_digest(_hotp(secret, t + d), code) for d in range(-window, window + 1))
