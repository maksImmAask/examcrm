
from django.urls import path

from .consumers import (
    AttemptMonitoringConsumer,
    ExamMonitoringConsumer,
)


websocket_urlpatterns = [
    path(
        "ws/v1/attempts/<uuid:attempt_id>/",
        AttemptMonitoringConsumer.as_asgi(),
        name="attempt-monitoring-v1",
    ),
    path(
        "ws/attempts/<uuid:attempt_id>/",
        AttemptMonitoringConsumer.as_asgi(),
        name="attempt-monitoring-legacy",
    ),
    path(
        "ws/v1/exams/<uuid:exam_id>/monitor/",
        ExamMonitoringConsumer.as_asgi(),
        name="exam-monitoring",
    ),
]
