from django.db.models import Q

from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from rest_framework.exceptions import APIException, PermissionDenied
from rest_framework import status

from .models import Grade
from .serializers import (
    PendingGradeSerializer,
    GradeTextAnswerSerializer,
)
from apps.attempts.models import Attempt

from config.api import AppError

from .review import build_review, build_student_result, load_attempt
from .services import (
    GradingError,
    can_review_attempt,
    grade_answer,
    grade_text_answer,
    publish_attempt_result,
    release_exam_result,
)


class GradingAPIException(APIException):

    def __init__(self, error):
        self.status_code = error.status_code

        super().__init__(
            detail={
                "code": error.code,
                "detail": error.detail,
            }
        )


class TeacherGradingAPIView(APIView):

    permission_classes = [IsAuthenticated]

    def check_teacher(self, user):
        if not user.is_active or user.role not in ("teacher", "admin"):
            raise PermissionDenied(
                "Доступ разрешён только преподавателям."
            )

    def get(self, request):
        self.check_teacher(request.user)

        grades = (
            Grade.objects
            .filter(
                status=Grade.Status.PENDING,
                grading_type=Grade.GradingType.MANUAL,
                answer__question__question_type="text",
            )
            .select_related(
                "answer",
                "answer__attempt",
                "answer__attempt__assignment",
                "answer__attempt__assignment__student",
                "answer__attempt__assignment__publication",
                "answer__question",
            )
            .order_by("created_at")
        )

        if request.user.role != "admin":
            grades = grades.filter(
                answer__attempt__assignment__publication__exam__owner=request.user,
            )

        serializer = PendingGradeSerializer(
            grades,
            many=True,
        )

        return Response(serializer.data)


class GradeTextAnswerAPIView(APIView):

    permission_classes = [IsAuthenticated]

    def post(self, request, grade_id):
        if (
            not request.user.is_active
            or request.user.role != "teacher"
        ):
            raise PermissionDenied(
                "Доступ разрешён только преподавателям."
            )

        serializer = GradeTextAnswerSerializer(
            data=request.data,
        )

        serializer.is_valid(raise_exception=True)

        try:
            grade_text_answer(
                grade_id=grade_id,
                teacher=request.user,
                points_awarded=serializer.validated_data[
                    "points_awarded"
                ],
                feedback=serializer.validated_data.get(
                    "feedback",
                    "",
                ),
            )
        except GradingError as error:
            raise GradingAPIException(error)

        grade = Grade.objects.select_related(
            "answer",
            "answer__question",
        ).get(pk=grade_id)

        return Response(
            PendingGradeSerializer(grade).data,
            status=status.HTTP_200_OK,
        )


class ReleaseExamResultAPIView(APIView):

    permission_classes = [IsAuthenticated]

    def post(self, request, result_id):
        if (
            not request.user.is_active
            or request.user.role != "teacher"
        ):
            raise PermissionDenied(
                "Доступ разрешён только преподавателям."
            )

        try:
            result = release_exam_result(
                result_id=result_id,
                teacher=request.user,
            )
        except GradingError as error:
            raise GradingAPIException(error)

        from apps.results.serializers import ExamResultSerializer

        return Response(
            ExamResultSerializer(result).data,
            status=status.HTTP_200_OK,
        )


def require_reviewer_role(user):
    if not user.is_active or user.role not in ("teacher", "admin"):
        raise AppError(
            "forbidden",
            "Операция доступна только преподавателю или администратору.",
            403,
        )


def get_reviewable_attempt(attempt_id, user):
    attempt = load_attempt(attempt_id)

    if attempt is None:
        raise AppError("not_found", "Попытка не найдена.", 404)

    if user.role == "student":
        if attempt.assignment.student_id == user.id:
            raise AppError(
                "forbidden",
                "Операция доступна только преподавателю или администратору.",
                403,
            )
        raise AppError("not_found", "Попытка не найдена.", 404)

    require_reviewer_role(user)

    if not can_review_attempt(user, attempt):
        raise AppError("not_found", "Попытка не найдена.", 404)

    return attempt


class AttemptReviewAPIView(APIView):

    permission_classes = [IsAuthenticated]

    def get(self, request, attempt_id):
        attempt = get_reviewable_attempt(attempt_id, request.user)

        if attempt.status == Attempt.Status.IN_PROGRESS:
            raise AppError(
                "attempt_not_submitted",
                "Попытка ещё не сдана.",
                409,
            )

        return Response(build_review(attempt))


class AttemptGradeAPIView(APIView):

    permission_classes = [IsAuthenticated]

    def put(self, request, attempt_id, question_id):
        get_reviewable_attempt(attempt_id, request.user)

        data = request.data

        for field in ("score", "base_revision"):
            if field not in data:
                raise AppError(
                    "validation_error",
                    f"Поле {field} обязательно.",
                    400,
                )

        grade, result = grade_answer(
            attempt_id=attempt_id,
            question_id=question_id,
            reviewer=request.user,
            score=data.get("score"),
            comment=data.get("comment", ""),
            base_revision=data.get("base_revision"),
            request=request,
        )

        attempt = Attempt.objects.only("status", "event_version").get(
            pk=attempt_id,
        )

        return Response({
            "attempt_id": str(attempt_id),
            "question_id": str(question_id),
            "score": int(grade.points_awarded),
            "max_score": int(grade.max_points),
            "comment": grade.feedback,
            "revision": grade.revision,
            "attempt_status": attempt.status,
            "result_status": result.status,
            "earned_points": result.earned_points,
            "total_points": result.total_points,
        })


class AttemptResultPublishAPIView(APIView):

    permission_classes = [IsAuthenticated]

    def post(self, request, attempt_id):
        get_reviewable_attempt(attempt_id, request.user)

        result = publish_attempt_result(
            attempt_id,
            request.user,
            request=request,
        )

        return Response({
            "attempt_id": str(attempt_id),
            "status": Attempt.Status.PUBLISHED,
            "result_id": str(result.id),
            "score": result.earned_points,
            "max_score": result.total_points,
            "percentage": result.percentage,
            "is_passed": result.is_passed,
            "released_at": result.released_at,
        })


class StudentAttemptResultAPIView(APIView):

    permission_classes = [IsAuthenticated]

    def get(self, request, attempt_id):
        user = request.user

        if not user.is_active or user.role != "student":
            raise AppError(
                "forbidden",
                "Доступ разрешён только студентам.",
                403,
            )

        attempt = load_attempt(attempt_id)

        if attempt is None or attempt.assignment.student_id != user.id:
            raise AppError("not_found", "Попытка не найдена.", 404)

        if attempt.status != Attempt.Status.PUBLISHED:
            raise AppError(
                "result_not_published",
                "Результат ещё не опубликован.",
                409,
                {"status": attempt.status},
            )

        return Response(build_student_result(attempt))
