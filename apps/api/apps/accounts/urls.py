from django.urls import path
from apps.accounts import views as v
urlpatterns = [
    path("auth/csrf", v.Csrf.as_view()), path("auth/login", v.Login.as_view()), path("auth/logout", v.Logout.as_view()),
    path("auth/me", v.Me.as_view()), path("auth/context", v.Context.as_view()), path("auth/register-teacher", v.RegisterTeacher.as_view()),
    path("auth/invite/<str:token>", v.InvitePreview.as_view()), path("auth/accept-invite", v.AcceptInvite.as_view()),
    path("auth/recover/confirm", v.RecoverConfirm.as_view()), path("auth/password", v.ChangePassword.as_view()),
    path("secretaries", v.Secretaries.as_view()), path("secretaries/<uuid:membership_id>", v.SecretaryDetail.as_view()),
    path("students/<uuid:student_id>/parent-invites", v.ParentInvite.as_view()),
    path("recovery-codes", v.RecoveryCodes.as_view()),
    path("admin/teachers", v.AdminTeachers.as_view()), path("super-admin/admins", v.SuperAdmins.as_view()),
    path("dashboard/<str:role>", v.Dashboard.as_view()),
]
