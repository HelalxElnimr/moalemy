from django.urls import path
from apps.attendance import views as v
urlpatterns = [
    path("sessions", v.Sessions.as_view()), path("sessions/generate", v.Generate.as_view()),
    path("sessions/<uuid:session_id>/cancel", v.Cancel.as_view()), path("sessions/<uuid:session_id>/reschedule", v.Reschedule.as_view()),
    path("sessions/<uuid:session_id>/attendance", v.View.as_view()), path("sessions/<uuid:session_id>/attendance/open", v.Open.as_view()),
    path("sessions/<uuid:session_id>/attendance/scan", v.Scan.as_view()), path("sessions/<uuid:session_id>/attendance/manual", v.Manual.as_view()),
    path("sessions/<uuid:session_id>/attendance/close", v.Close.as_view()), path("attendance/<uuid:attendance_id>", v.Correct.as_view()),
    path("sessions/<uuid:session_id>/absentees", v.Absentees.as_view()), path("sessions/<uuid:session_id>/absentees/<uuid:student_id>/follow-ups", v.FollowUp.as_view()),
    path("parent/children/<uuid:student_id>/attendance", v.ParentAttendance.as_view()),
]
