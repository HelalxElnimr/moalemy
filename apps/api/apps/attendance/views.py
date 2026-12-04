from rest_framework import serializers as s
from rest_framework.response import Response
from rest_framework.views import APIView
from drf_spectacular.utils import extend_schema
from core.auth import require
from apps.accounts.views import ip_of
from apps.attendance import services as svc

STAFF = [require("teacher", "secretary")]; TEACHER = [require("teacher")]
def body(c, r): d = c(data=r.data); d.is_valid(raise_exception=True); return d.validated_data
class GenIn(s.Serializer): group_id = s.UUIDField(); date_from = s.DateField(); date_to = s.DateField()
class SlotIn(s.Serializer): group_id = s.UUIDField(); date = s.DateField(); start_time = s.TimeField(); end_time = s.TimeField()
class ReschedIn(s.Serializer): date = s.DateField(); start_time = s.TimeField(); end_time = s.TimeField(); reason = s.CharField(max_length=300)
class ReasonIn(s.Serializer): reason = s.CharField(max_length=300)
class ScanIn(s.Serializer): qr = s.CharField(max_length=200)
class ManualIn(s.Serializer): student_id = s.UUIDField(); reason = s.CharField(max_length=300)
class CorrectIn(s.Serializer): status = s.ChoiceField(choices=["present", "absent"]); reason = s.CharField(max_length=300)
class FollowIn(s.Serializer): method = s.ChoiceField(choices=["call", "whatsapp", "other"]); outcome = s.ChoiceField(choices=sorted(svc.OUTCOMES)); note = s.CharField(required=False, allow_blank=True, max_length=500)

class Sessions(APIView):
    permission_classes = STAFF
    def get(self, r):
        q = r.query_params; return Response(svc.list_sessions(r.user, q.get("date"), q.get("group"), q.get("status")))
    @extend_schema(request=SlotIn)
    def post(self, r): v = body(SlotIn, r); return Response(svc.create_makeup(r.user, v["group_id"], v["date"], v["start_time"], v["end_time"], ip_of(r)), status=201)
class Generate(APIView):
    permission_classes = TEACHER
    @extend_schema(request=GenIn)
    def post(self, r): v = body(GenIn, r); return Response({"created": svc.generate(r.user, v["group_id"], v["date_from"], v["date_to"], ip_of(r))})
class Cancel(APIView):
    permission_classes = TEACHER
    @extend_schema(request=ReasonIn)
    def post(self, r, session_id): return Response(svc.cancel(r.user, session_id, body(ReasonIn, r)["reason"], ip_of(r)))
class Reschedule(APIView):
    permission_classes = TEACHER
    @extend_schema(request=ReschedIn)
    def post(self, r, session_id): v = body(ReschedIn, r); return Response(svc.reschedule(r.user, session_id, v["date"], v["start_time"], v["end_time"], v["reason"], ip_of(r)))
class Open(APIView):
    permission_classes = STAFF
    def post(self, r, session_id): return Response(svc.open_attendance(r.user, session_id, ip_of(r)))
class Scan(APIView):
    permission_classes = STAFF
    @extend_schema(request=ScanIn)
    def post(self, r, session_id): return Response(svc.scan(r.user, session_id, body(ScanIn, r)["qr"], ip_of(r)))
class Manual(APIView):
    permission_classes = STAFF
    @extend_schema(request=ManualIn)
    def post(self, r, session_id): v = body(ManualIn, r); return Response(svc.manual(r.user, session_id, v["student_id"], v["reason"], ip_of(r)))
class View(APIView):
    permission_classes = STAFF
    def get(self, r, session_id): return Response(svc.view(r.user, session_id))
class Close(APIView):
    permission_classes = STAFF
    def post(self, r, session_id): return Response(svc.close(r.user, session_id, ip_of(r)))
class Correct(APIView):
    permission_classes = STAFF
    @extend_schema(request=CorrectIn)
    def patch(self, r, attendance_id): v = body(CorrectIn, r); return Response(svc.correct(r.user, attendance_id, v["status"], v["reason"], ip_of(r)))
class Absentees(APIView):
    permission_classes = STAFF
    def get(self, r, session_id): return Response(svc.absentees(r.user, session_id))
class FollowUp(APIView):
    permission_classes = STAFF
    @extend_schema(request=FollowIn)
    def post(self, r, session_id, student_id): v = body(FollowIn, r); return Response(svc.follow_up(r.user, session_id, student_id, v["method"], v["outcome"], v.get("note"), ip_of(r)), status=201)
class ParentAttendance(APIView):
    permission_classes = [require("parent")]
    def get(self, r, student_id): return Response(svc.parent_child_attendance(r.user, student_id))
