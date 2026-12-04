from django.urls import path
from apps.students import views as v
urlpatterns = [
    path("subjects", v.Subjects.as_view()), path("groups", v.Groups.as_view()), path("groups/<uuid:group_id>", v.GroupDetail.as_view()),
    path("students", v.Students.as_view()), path("students/<uuid:student_id>", v.StudentDetail.as_view()),
    path("students/<uuid:student_id>/archive", v.StudentArchive.as_view()), path("students/<uuid:student_id>/enrollments", v.StudentEnroll.as_view()),
    path("students/<uuid:student_id>/enrollments/<uuid:group_id>", v.StudentUnenroll.as_view()), path("students/<uuid:student_id>/transfer", v.StudentTransfer.as_view()),
    path("students/<uuid:student_id>/qr", v.StudentQr.as_view()), path("qr/<str:token>", v.QrResolve.as_view()),
    path("parent/children", v.ParentChildren.as_view()),
]
