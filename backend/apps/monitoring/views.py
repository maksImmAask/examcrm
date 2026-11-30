from django.db.models import Prefetch
from django.shortcuts import get_object_or_404

from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework.exceptions import PermissionDenied

from apps.answers.models import Answer
from apps.attempts.models import Attempt
from apps.exams.models import Exam, ExamAssignment

from .serializers import StudentAttemptMonitoringSerializer


class ExamMonitoringView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, exam_id):
        user = request.user

        if not user.is_active:
            raise PermissionDenied("Account is inactive.")

        if user.role not in ("teacher", "admin"):
            raise PermissionDenied(
                "Only teachers and administrators can monitor exams."
            )

        exam = get_object_or_404(
            Exam.objects.select_related("owner"),
            pk=exam_id,
        )

        if user.role == "teacher" and exam.owner_id != user.id:
            raise PermissionDenied(
                "You do not have permission to monitor this exam."
            )

        assignments = (
            ExamAssignment.objects
            .filter(publication__exam=exam)
            .select_related(
                "student",
                "publication",
            )
            .prefetch_related(
                Prefetch(
                    "attempt__answers",
                    queryset=Answer.objects.only(
                        "id",
                        "attempt_id",
                        "value",
                    ),
                )
            )
            .order_by("student__last_name", "student__first_name", "student__username")
        )

        total_questions = exam.publication.questions.count()
        rows = []

        for assignment in assignments:
            student = assignment.student

            try:
                attempt = assignment.attempt
            except Attempt.DoesNotExist:
                attempt = None

            if attempt is None:
                answered_questions = 0
                status = "not_started"
                started_at = None
                deadline_at = None
                finished_at = None
                finish_reason = None
                event_version = 0
            else:
                answered_questions = sum(
                    1
                    for answer in attempt.answers.all()
                    if answer.value is not None
                )

                status = attempt.status
                started_at = attempt.started_at
                deadline_at = attempt.deadline_at
                finished_at = attempt.finished_at
                finish_reason = attempt.finish_reason
                event_version = attempt.event_version

            progress_percent = (
                round(answered_questions * 100 / total_questions)
                if total_questions
                else 0
            )

            rows.append({
                "assignment_id": assignment.id,
                "student_id": student.id,
                "username": student.username,
                "first_name": student.first_name,
                "last_name": student.last_name,
                "status": status,
                "started_at": started_at,
                "deadline_at": deadline_at,
                "finished_at": finished_at,
                "finish_reason": finish_reason,
                "answered_questions": answered_questions,
                "total_questions": total_questions,
                "progress_percent": progress_percent,
                "event_version": event_version,
                "assigned_at": assignment.assigned_at,
            })

        serializer = StudentAttemptMonitoringSerializer(
            rows,
            many=True,
        )

        started_count = sum(
            1 for row in rows
            if row["status"] != "not_started"
        )
        finished_count = sum(
            1 for row in rows
            if row["status"] == Attempt.Status.SUBMITTED
        )
        in_progress_count = sum(
            1 for row in rows
            if row["status"] == Attempt.Status.IN_PROGRESS
        )

        return Response({
            "exam": {
                "id": str(exam.id),
                "name": exam.name,
                "status": exam.status,
                "total_questions": total_questions,
            },
            "statistics": {
                "total_students": len(rows),
                "not_started": len(rows) - started_count,
                "in_progress": in_progress_count,
                "submitted": finished_count,
            },
            "students": serializer.data,
        })
