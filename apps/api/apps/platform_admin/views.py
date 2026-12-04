from rest_framework import serializers as s
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView
from drf_spectacular.utils import extend_schema
from core.auth import require
from apps.accounts.views import ip_of
from apps.platform_admin import services as svc
ADM = [require("admin", "super_admin")]; SUP = [require("super_admin")]
def body(c, r): d = c(data=r.data); d.is_valid(raise_exception=True); return d.validated_data
class StatusIn(s.Serializer): is_active = s.BooleanField(); reason = s.CharField(max_length=200)
class AdminIn(s.Serializer): full_name = s.CharField(max_length=120); phone = s.CharField(); password = s.CharField(); role = s.ChoiceField(choices=["admin", "super_admin"], default="admin"); permissions = s.ListField(child=s.CharField(), required=False)
class AdminPatch(s.Serializer): permissions = s.ListField(child=s.CharField(), required=False); is_active = s.BooleanField(required=False)
class ReqIn(s.Serializer): subject = s.CharField(max_length=160); body = s.CharField(max_length=2000)
class ReqPatch(s.Serializer): status = s.CharField(required=False); take = s.BooleanField(required=False)
class GrantIn(s.Serializer): scope = s.CharField(); hours = s.IntegerField(min_value=1, max_value=72)
class PolicyIn(GrantIn): request_id = s.UUIDField(); admin_user_id = s.UUIDField(); reason = s.CharField(max_length=200)

class PublicSettings(APIView):
    permission_classes = [AllowAny]; authentication_classes = []
    def get(self, r): return Response(svc.get_settings(public=True))
class Users(APIView):
    permission_classes = ADM
    def get(self, r): q = r.query_params; return Response(svc.search_users(r.user, q.get("q"), q.get("role")))
class UserStatus(APIView):
    permission_classes = ADM
    @extend_schema(request=StatusIn)
    def post(self, r, user_id): v = body(StatusIn, r); return Response(svc.set_user_active(r.user, user_id, v["is_active"], v["reason"], ip_of(r)))
class Teachers(APIView):
    permission_classes = ADM
    def get(self, r): return Response(svc.list_teachers(r.user, r.query_params.get("q")))
class Stats(APIView):
    permission_classes = ADM
    def get(self, r): return Response(svc.stats(r.user))
class Audit(APIView):
    permission_classes = ADM
    def get(self, r): q = r.query_params; return Response(svc.audit_logs(r.user, q.get("action"), q.get("tenant"), q.get("actor"), q.get("before"), q.get("limit", 50)))
class AdminRequests(APIView):
    permission_classes = ADM
    def get(self, r): return Response(svc.list_requests(r.user, r.query_params.get("status")))
class AdminRequest(APIView):
    permission_classes = ADM
    @extend_schema(request=ReqPatch)
    def patch(self, r, rid): v = body(ReqPatch, r); return Response(svc.update_request(r.user, rid, v.get("status"), v.get("take", False), ip_of(r)))
class SupStudents(APIView):
    permission_classes = ADM
    def get(self, r, rid): return Response(svc.support_students(r.user, rid, ip_of(r)))
class SupDues(APIView):
    permission_classes = ADM
    def get(self, r, rid): return Response(svc.support_dues(r.user, rid, ip_of(r)))
class Admins(APIView):
    permission_classes = SUP
    def get(self, r): return Response(svc.list_admins(r.user))
    @extend_schema(request=AdminIn)
    def post(self, r): v = body(AdminIn, r); return Response(svc.create_admin_with_perms(r.user, v["full_name"], v["phone"], v["password"], v["role"], v.get("permissions"), ip_of(r)), status=201)
class AdminOne(APIView):
    permission_classes = SUP
    @extend_schema(request=AdminPatch)
    def patch(self, r, user_id): v = body(AdminPatch, r); return Response(svc.update_admin(r.user, user_id, v.get("permissions"), v.get("is_active"), ip_of(r)))
class Settings(APIView):
    permission_classes = SUP
    def get(self, r): return Response(svc.get_settings())
    def put(self, r): return Response(svc.put_settings(r.user, dict(r.data), ip_of(r)))
class PolicyGrant(APIView):
    permission_classes = SUP
    @extend_schema(request=PolicyIn)
    def post(self, r): v = body(PolicyIn, r); return Response(svc.policy_grant(r.user, v["request_id"], v["admin_user_id"], v["scope"], v["hours"], v["reason"], ip_of(r)), status=201)
class MyRequests(APIView):
    permission_classes = [require("teacher", "secretary", "parent")]
    def get(self, r): return Response(svc.my_requests(r.user))
    @extend_schema(request=ReqIn)
    def post(self, r): v = body(ReqIn, r); return Response(svc.create_request(r.user, v["subject"], v["body"], ip_of(r)), status=201)
class TeacherGrant(APIView):
    permission_classes = [require("teacher")]
    @extend_schema(request=GrantIn)
    def post(self, r, rid): v = body(GrantIn, r); return Response(svc.teacher_grant(r.user, rid, v["scope"], v["hours"], ip_of(r)), status=201)
class TeacherRevoke(APIView):
    permission_classes = [require("teacher")]
    def post(self, r, gid): return Response(svc.teacher_revoke(r.user, gid, ip_of(r)))
