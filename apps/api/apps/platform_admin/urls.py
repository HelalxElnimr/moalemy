from django.urls import path
from apps.platform_admin import views as v
urlpatterns = [
    path("public/settings", v.PublicSettings.as_view()),
    path("admin/users", v.Users.as_view()), path("admin/users/<uuid:user_id>/status", v.UserStatus.as_view()), path("admin/teachers/list", v.Teachers.as_view()), path("admin/stats", v.Stats.as_view()),
    path("admin/audit-logs", v.Audit.as_view()), path("admin/support-requests", v.AdminRequests.as_view()), path("admin/support-requests/<uuid:rid>", v.AdminRequest.as_view()),
    path("admin/support-requests/<uuid:rid>/students", v.SupStudents.as_view()), path("admin/support-requests/<uuid:rid>/dues", v.SupDues.as_view()),
    path("super-admin/admins/list", v.Admins.as_view()), path("super-admin/admins/<uuid:user_id>", v.AdminOne.as_view()),
    path("super-admin/settings", v.Settings.as_view()), path("super-admin/support-grants", v.PolicyGrant.as_view()),
    path("support/requests", v.MyRequests.as_view()), path("support/requests/<uuid:rid>/grants", v.TeacherGrant.as_view()), path("support/grants/<uuid:gid>/revoke", v.TeacherRevoke.as_view()),
]
