
from django.contrib import admin
from django.urls import path, include

from drf_spectacular.views import (
    SpectacularAPIView,
    SpectacularSwaggerView,
    SpectacularRedocView,
)


urlpatterns = [
    path("admin/", admin.site.urls),

    path("api/v1/", include("apps.users.urls")),
    path("api/v1/", include("apps.groups.urls")),
    path("api/v1/", include("apps.questions.urls")),
    path("api/v1/", include("apps.exams.urls")),
    path("api/v1/", include("apps.attempts.urls")),
    path("api/v1/", include("apps.grading.urls")),
    path("api/v1/", include("apps.results.urls")),
    path("api/v1/", include("apps.monitoring.urls")),
    path("api/v1/", include("apps.audit.urls")),

    path(
        "api/schema/",
        SpectacularAPIView.as_view(),
        name="schema",
    ),
    path(
        "api/docs/",
        SpectacularSwaggerView.as_view(url_name="schema"),
        name="swagger-ui",
    ),
    path(
        "api/redoc/",
        SpectacularRedocView.as_view(url_name="schema"),
        name="redoc",
    ),
]
