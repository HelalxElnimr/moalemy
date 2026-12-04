from rest_framework import serializers as s
from rest_framework.response import Response
from rest_framework.views import APIView
from drf_spectacular.utils import extend_schema
from core.auth import require
from apps.accounts.views import ip_of
from apps.students import services as svc

STAFF = [require("teacher", "secretary")]
class Sched(s.Serializer):
    weekday = s.IntegerField(min_value=0, max_value=6); start_time = s.TimeField(format="%H:%M"); end_time = s.TimeField(format="%H:%M")
    def to_internal_value(self, d):
        v = super().to_internal_value(d); return {"weekday": v["weekday"], "start_time": v["start_time"].strftime("%H:%M"), "end_time": v["end_time"].strftime("%H:%M")}
class GroupIn(s.Serializer):
    name = s.CharField(max_length=120); subject_id = s.UUIDField(required=False, allow_null=True); stage = s.CharField(max_length=60); grade_level = s.CharField(max_length=60)
    location = s.CharField(required=False, allow_blank=True, allow_null=True, max_length=200); monthly_fee_piasters = s.IntegerField(min_value=0, max_value=10**9, required=False)
    schedules = Sched(many=True, required=False)
class GroupPatch(GroupIn):
    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        for f in self.fields.values(): f.required = False
class StudentIn(s.Serializer):
    full_name = s.CharField(max_length=120); parent_phone = s.CharField(); student_phone = s.CharField(required=False, allow_blank=True, allow_null=True)
    stage = s.CharField(required=False, allow_blank=True, max_length=60); grade_level = s.CharField(required=False, allow_blank=True, max_length=60)
    teacher_notes = s.CharField(required=False, allow_blank=True, max_length=2000); group_id = s.UUIDField(required=False)
class StudentPatch(StudentIn):
    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        for f in self.fields.values(): f.required = False
class EnrollIn(s.Serializer):
    group_id = s.UUIDField(); monthly_fee_override_piasters = s.IntegerField(min_value=0, required=False)
class TransferIn(s.Serializer):
    from_group_id = s.UUIDField(); to_group_id = s.UUIDField()
class SubjectIn(s.Serializer): name = s.CharField(max_length=80)
def body(ser_cls, request, partial=False):
    d = ser_cls(data=request.data, partial=partial); d.is_valid(raise_exception=True); return d.validated_data

class Subjects(APIView):
    permission_classes = STAFF
    def get(self, r): return Response(svc.list_subjects(r.user))
    @extend_schema(request=SubjectIn)
    def post(self, r): svc.need(r.user, "groups.create"); return Response(svc.create_subject(r.user, body(SubjectIn, r)["name"]), status=201)
class Groups(APIView):
    permission_classes = STAFF
    def get(self, r): return Response(svc.list_groups(r.user, r.query_params.get("status", "active")))
    @extend_schema(request=GroupIn)
    def post(self, r): return Response(svc.create_group(r.user, body(GroupIn, r), ip_of(r)), status=201)
class GroupDetail(APIView):
    permission_classes = STAFF
    def get(self, r, group_id): return Response(svc.get_group(r.user, group_id))
    @extend_schema(request=GroupPatch)
    def patch(self, r, group_id): return Response(svc.update_group(r.user, group_id, body(GroupPatch, r, True), ip_of(r)))
    def delete(self, r, group_id): svc.need(r.user, "groups.create"); svc.archive_group(r.user, group_id, ip_of(r)); return Response({"ok": True})
class Students(APIView):
    permission_classes = STAFF
    def get(self, r):
        q = r.query_params; return Response(svc.list_students(r.user, q.get("q"), q.get("group_id"), q.get("status", "active"), q.get("limit", 50), q.get("offset", 0)))
    @extend_schema(request=StudentIn)
    def post(self, r): return Response(svc.create_student(r.user, body(StudentIn, r), ip_of(r)), status=201)
class StudentDetail(APIView):
    permission_classes = STAFF
    def get(self, r, student_id): return Response(svc.get_student(r.user, student_id))
    @extend_schema(request=StudentPatch)
    def patch(self, r, student_id): return Response(svc.update_student(r.user, student_id, body(StudentPatch, r, True), ip_of(r)))
class StudentArchive(APIView):
    permission_classes = [require("teacher")]       # archiving is teacher-only
    def post(self, r, student_id): svc.archive_student(r.user, student_id, ip=ip_of(r)); return Response({"ok": True})
    def delete(self, r, student_id): svc.archive_student(r.user, student_id, restore=True, ip=ip_of(r)); return Response({"ok": True})
class StudentEnroll(APIView):
    permission_classes = STAFF
    @extend_schema(request=EnrollIn)
    def post(self, r, student_id):
        v = body(EnrollIn, r); svc.enroll(r.user, student_id, v["group_id"], v.get("monthly_fee_override_piasters"), ip_of(r)); return Response(svc.get_student(r.user, student_id), status=201)
class StudentUnenroll(APIView):
    permission_classes = STAFF
    def delete(self, r, student_id, group_id): svc.unenroll(r.user, student_id, group_id, ip_of(r)); return Response({"ok": True})
class StudentTransfer(APIView):
    permission_classes = STAFF
    @extend_schema(request=TransferIn)
    def post(self, r, student_id):
        v = body(TransferIn, r); svc.transfer(r.user, student_id, v["from_group_id"], v["to_group_id"], ip_of(r)); return Response(svc.get_student(r.user, student_id))
class StudentQr(APIView):
    permission_classes = STAFF
    def post(self, r, student_id): return Response({"qr_token": svc.issue_qr(r.user, student_id, ip_of(r)), "note": "يظهر مرة واحدة فقط"}, status=201)
class QrResolve(APIView):
    permission_classes = STAFF
    def get(self, r, token): return Response(svc.resolve_qr(r.user, token))
class ParentChildren(APIView):
    permission_classes = [require("parent")]
    def get(self, r): return Response(svc.parent_children(r.user))
