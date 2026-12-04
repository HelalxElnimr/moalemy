from rest_framework import serializers as s
from rest_framework.response import Response
from rest_framework.views import APIView
from drf_spectacular.utils import extend_schema
from core.auth import require
from apps.accounts.views import ip_of
from apps.exams import services as svc
STAFF = [require("teacher", "secretary")]; TEACHER = [require("teacher")]
def body(c, r): d = c(data=r.data); d.is_valid(raise_exception=True); return d.validated_data
class ExamIn(s.Serializer):
    group_id = s.UUIDField(); subject_id = s.UUIDField(required=False, allow_null=True); title = s.CharField(max_length=160); exam_date = s.DateField()
    max_score = s.CharField(); pass_score = s.CharField(required=False, allow_null=True); description = s.CharField(required=False, allow_blank=True, max_length=1000); show_rank = s.BooleanField(required=False)
class ExamPatch(s.Serializer):
    title = s.CharField(max_length=160, required=False); exam_date = s.DateField(required=False); max_score = s.CharField(required=False); pass_score = s.CharField(required=False, allow_null=True)
    description = s.CharField(required=False, allow_blank=True, max_length=1000); show_rank = s.BooleanField(required=False)
class ResultIn(s.Serializer): student_id = s.UUIDField(); status = s.ChoiceField(choices=["scored", "absent_from_exam"], required=False); score = s.CharField(required=False, allow_null=True, allow_blank=True)
class ResultsIn(s.Serializer): results = ResultIn(many=True)
class PublishIn(s.Serializer): published = s.BooleanField()

class Exams(APIView):
    permission_classes = STAFF
    def get(self, r): return Response(svc.list_exams(r.user, r.query_params.get("group")))
    @extend_schema(request=ExamIn)
    def post(self, r):
        if r.user.ctx_role != "teacher": from core.responses import ApiError; raise ApiError(403, "FORBIDDEN", "للمعلم فقط")
        return Response(svc.create_exam(r.user, body(ExamIn, r), ip_of(r)), status=201)
class ExamDetail(APIView):
    permission_classes = STAFF
    def get(self, r, exam_id): return Response(svc.get_exam(r.user, exam_id))
    @extend_schema(request=ExamPatch)
    def patch(self, r, exam_id):
        if r.user.ctx_role != "teacher": from core.responses import ApiError; raise ApiError(403, "FORBIDDEN", "للمعلم فقط")
        return Response(svc.update_exam(r.user, exam_id, body(ExamPatch, r), ip_of(r)))
class Results(APIView):
    permission_classes = TEACHER
    @extend_schema(request=ResultsIn)
    def put(self, r, exam_id):
        v = body(ResultsIn, r); return Response(svc.save_results(r.user, exam_id, [{k: (str(x) if k == "student_id" else x) for k, x in i.items()} for i in v["results"]], ip_of(r)))
class Publish(APIView):
    permission_classes = TEACHER
    @extend_schema(request=PublishIn)
    def post(self, r, exam_id): return Response(svc.publish(r.user, exam_id, body(PublishIn, r)["published"], ip_of(r)))
class History(APIView):
    permission_classes = STAFF
    def get(self, r, exam_id, student_id): return Response(svc.result_history(r.user, exam_id, student_id))
class Progress(APIView):
    permission_classes = STAFF
    def get(self, r, student_id): return Response(svc.student_progress(r.user, student_id))
class ParentExams(APIView):
    permission_classes = [require("parent")]
    def get(self, r, student_id): return Response(svc.parent_exams(r.user, student_id))
