import uuid
from rest_framework.renderers import JSONRenderer
from rest_framework import exceptions as drf_exc

class ApiError(Exception):
    def __init__(self, status, code, message_ar, fields=None):
        self.status, self.code, self.message_ar, self.fields = status, code, message_ar, fields or {}

class EnvelopeRenderer(JSONRenderer):
    def render(self, data, accepted_media_type=None, renderer_context=None):
        resp = (renderer_context or {}).get("response")
        if resp is not None and resp.status_code >= 400:
            return super().render(data, accepted_media_type, renderer_context)
        if isinstance(data, dict) and ("data" in data or "error" in data):
            return super().render(data, accepted_media_type, renderer_context)
        return super().render({"data": data}, accepted_media_type, renderer_context)

def _err(status, code, msg, fields=None):
    from rest_framework.response import Response
    return Response({"error": {"code": code, "message_ar": msg, "fields": fields or {}, "request_id": uuid.uuid4().hex[:12]}}, status=status)

def exception_handler(exc, context):
    if isinstance(exc, ApiError):
        return _err(exc.status, exc.code, exc.message_ar, exc.fields)
    if isinstance(exc, drf_exc.ValidationError):
        fields = exc.detail if isinstance(exc.detail, dict) else {"non_field_errors": exc.detail}
        return _err(400, "VALIDATION_ERROR", "البيانات المدخلة غير صحيحة", {k: [str(x) for x in (v if isinstance(v, list) else [v])] for k, v in fields.items()})
    if isinstance(exc, (drf_exc.NotAuthenticated, drf_exc.AuthenticationFailed)):
        return _err(401, "NOT_AUTHENTICATED", "سجّل الدخول للمتابعة")
    if isinstance(exc, drf_exc.PermissionDenied):
        return _err(403, "FORBIDDEN", str(exc.detail) if getattr(exc, "default_code", "") == "permission_denied" and False else "ليس لديك صلاحية لهذا الإجراء")
    if isinstance(exc, drf_exc.NotFound):
        return _err(404, "NOT_FOUND", "غير موجود")
    from rest_framework.views import exception_handler as drf_handler
    resp = drf_handler(exc, context)
    if resp is not None:
        return _err(resp.status_code, "ERROR", "تعذر تنفيذ الطلب")
    return None
