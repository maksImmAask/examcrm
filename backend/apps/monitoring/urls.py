from django.urls import path

from .views import ExamMonitoringView


urlpatterns = [
    path(
        "exams/<uuid:exam_id>/monitoring/",
        ExamMonitoringView.as_view(),
        name="exam-monitoring",
    ),
]
