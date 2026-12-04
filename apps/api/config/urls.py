from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView
urlpatterns = [
    path("api/v1/", include("apps.accounts.urls")),
    path("api/v1/", include("apps.students.urls")),
    path("api/v1/", include("apps.attendance.urls")),
    path("api/v1/", include("apps.finance.urls")),
    path("api/v1/", include("apps.exams.urls")),
    path("api/v1/", include("apps.platform_admin.urls")),
    path("api/schema", SpectacularAPIView.as_view(), name="schema"),
    path("api/docs", SpectacularSwaggerView.as_view(url_name="schema")),
]
