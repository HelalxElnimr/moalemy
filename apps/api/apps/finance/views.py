import uuid
from rest_framework import serializers as s
from rest_framework.response import Response
from rest_framework.views import APIView
from drf_spectacular.utils import extend_schema
from core.auth import require
from core.responses import ApiError
from apps.accounts.views import ip_of
from apps.finance import services as svc
STAFF = [require("teacher", "secretary")]; TEACHER = [require("teacher")]
def body(c, r): d = c(data=r.data); d.is_valid(raise_exception=True); return d.validated_data
class GenIn(s.Serializer): month = s.CharField(); group_id = s.UUIDField(required=False)
class AllocIn(s.Serializer): charge_id = s.UUIDField(required=False); booklet_order_id = s.UUIDField(required=False); amount_piasters = s.IntegerField(min_value=1, max_value=10**10)
class PayIn(s.Serializer):
    student_id = s.UUIDField(); method = s.ChoiceField(choices=["cash", "transfer", "other"]); amount_piasters = s.IntegerField(min_value=1, max_value=10**10)
    allocations = AllocIn(many=True); note = s.CharField(required=False, allow_blank=True, max_length=300); idempotency_key = s.UUIDField(required=False)
class AdjIn(s.Serializer):
    kind = s.ChoiceField(choices=["reversal", "discount", "write_off", "correction"]); reason = s.CharField(max_length=300); payment_id = s.UUIDField(required=False); charge_id = s.UUIDField(required=False); amount_piasters = s.IntegerField(required=False)
class BookletIn(s.Serializer): title = s.CharField(max_length=160); grade_level = s.CharField(required=False, allow_blank=True); price_piasters = s.IntegerField(min_value=0, max_value=10**9); stock_qty = s.IntegerField(min_value=0, required=False)
class OrderIn(s.Serializer): student_id = s.UUIDField()
class DeliveryIn(s.Serializer): delivered = s.BooleanField()

class Dues(APIView):
    permission_classes = STAFF
    def get(self, r):
        q = r.query_params; lim = min(max(int(q.get("limit", 2000) or 2000), 1), 5000) if str(q.get("limit", "2000")).isdigit() else 2000
        return Response(svc.charges(r.user, q.get("month"), q.get("group"), q.get("status"), q.get("student"))[:lim])
class Generate(APIView):
    permission_classes = TEACHER
    @extend_schema(request=GenIn)
    def post(self, r): v = body(GenIn, r); return Response({"created": svc.generate_charges(r.user, v["month"], v.get("group_id"), ip_of(r))})
class Payments(APIView):
    permission_classes = STAFF
    def get(self, r): q = r.query_params; return Response(svc.list_payments(r.user, q.get("student"), q.get("date")))
    @extend_schema(request=PayIn)
    def post(self, r):
        v = dict(body(PayIn, r)); k = r.headers.get("Idempotency-Key") or v.get("idempotency_key")
        try: v["idempotency_key"] = uuid.UUID(str(k))
        except Exception: raise ApiError(400, "IDEMPOTENCY_KEY_REQUIRED", "مفتاح منع التكرار مطلوب")
        res = svc.create_payment(r.user, v, ip_of(r)); return Response(res, status=200 if res.get("replayed") else 201)
class PaymentDetail(APIView):
    permission_classes = STAFF
    def get(self, r, payment_id): return Response(svc.payment_view(r.user, payment_id))
class Receipt(APIView):
    permission_classes = STAFF
    def get(self, r, no): return Response(svc.receipt(r.user, no))
class Adjust(APIView):
    permission_classes = STAFF           # per-kind rules enforced in the service (teacher; discount also for secretary with discounts.apply)
    @extend_schema(request=AdjIn)
    def post(self, r): v = body(AdjIn, r); return Response(svc.adjust(r.user, v["kind"], v["reason"], v.get("payment_id"), v.get("charge_id"), v.get("amount_piasters"), ip_of(r)), status=201)
class Report(APIView):
    permission_classes = STAFF
    def get(self, r, kind):
        q = r.query_params
        if kind == "overdue": return Response(svc.report_overdue(r.user))
        if kind in ("daily", "monthly"): return Response(svc.report_collection(r.user, kind, q.get("date"), q.get("month")))
        raise ApiError(404, "NOT_FOUND", "غير موجود")
class Booklets(APIView):
    permission_classes = STAFF
    def get(self, r): return Response(svc.list_booklets(r.user))
    @extend_schema(request=BookletIn)
    def post(self, r): return Response(svc.create_booklet(r.user, body(BookletIn, r), ip_of(r)), status=201)
class BookletOrder(APIView):
    permission_classes = STAFF
    @extend_schema(request=OrderIn)
    def post(self, r, booklet_id): return Response(svc.order_booklet(r.user, booklet_id, body(OrderIn, r)["student_id"], ip_of(r)), status=201)
class StudentBooklets(APIView):
    permission_classes = STAFF
    def get(self, r, student_id): return Response(svc.booklet_orders(r.user, student_id=student_id))
class Delivery(APIView):
    permission_classes = STAFF
    @extend_schema(request=DeliveryIn)
    def post(self, r, order_id): return Response(svc.set_delivery(r.user, order_id, body(DeliveryIn, r)["delivered"], ip_of(r)))
class ParentFinance(APIView):
    permission_classes = [require("parent")]
    def get(self, r, student_id): return Response(svc.parent_finance(r.user, student_id))
