from django.urls import path

from .views import (
    TeacherGradingAPIView,
    GradeTextAnswerAPIView,
    ReleaseExamResultAPIView,
    AttemptReviewAPIView,
    AttemptGradeAPIView,
    AttemptResultPublishAPIView,
    StudentAttemptResultAPIView,
)


urlpatterns = [
    path(
        "grading/pending/",
        TeacherGradingAPIView.as_view(),
        name="grading-pending",
    ),
    path(
        "grading/<uuid:grade_id>/",
        GradeTextAnswerAPIView.as_view(),
        name="grading-grade",
    ),
    path(
        "results/<uuid:result_id>/release/",
        ReleaseExamResultAPIView.as_view(),
        name="result-release",
    ),
    path(
        "attempts/<uuid:attempt_id>/review/",
        AttemptReviewAPIView.as_view(),
        name="attempt-review",
    ),
    path(
        "attempts/<uuid:attempt_id>/grades/<uuid:question_id>/",
        AttemptGradeAPIView.as_view(),
        name="attempt-grade",
    ),
    path(
        "attempts/<uuid:attempt_id>/result/publish/",
        AttemptResultPublishAPIView.as_view(),
        name="attempt-result-publish",
    ),
    path(
        "attempts/<uuid:attempt_id>/result/",
        StudentAttemptResultAPIView.as_view(),
        name="attempt-result",
    ),
]
