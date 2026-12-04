from django.urls import path
from apps.exams import views as v
urlpatterns = [
    path("exams", v.Exams.as_view()), path("exams/<uuid:exam_id>", v.ExamDetail.as_view()), path("exams/<uuid:exam_id>/results", v.Results.as_view()),
    path("exams/<uuid:exam_id>/publish", v.Publish.as_view()), path("exams/<uuid:exam_id>/students/<uuid:student_id>/history", v.History.as_view()),
    path("students/<uuid:student_id>/exam-progress", v.Progress.as_view()), path("parent/children/<uuid:student_id>/exams", v.ParentExams.as_view()),
]
