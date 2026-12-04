from django.urls import path
from apps.finance import views as v
urlpatterns = [
    path("finance/dues", v.Dues.as_view()), path("finance/charges/generate", v.Generate.as_view()), path("finance/adjustments", v.Adjust.as_view()),
    path("finance/reports/<str:kind>", v.Report.as_view()),
    path("payments", v.Payments.as_view()), path("payments/<uuid:payment_id>", v.PaymentDetail.as_view()), path("receipts/<int:no>", v.Receipt.as_view()),
    path("booklets", v.Booklets.as_view()), path("booklets/<uuid:booklet_id>/orders", v.BookletOrder.as_view()),
    path("students/<uuid:student_id>/booklet-orders", v.StudentBooklets.as_view()), path("booklet-orders/<uuid:order_id>/delivery", v.Delivery.as_view()),
    path("parent/children/<uuid:student_id>/finance", v.ParentFinance.as_view()),
]
