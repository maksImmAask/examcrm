from django.core.paginator import EmptyPage, PageNotAnInteger, Paginator
from django.db.models import Prefetch, Q
from django.utils import timezone

from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from .presence import get_online_student_ids
from apps.answers.models import Answer
from apps.attempts.models import Attempt
from apps.exams.models import Exam, ExamAssignment, ExamPublication
from config.api import AppError

from apps.attempts.serializers import publication_stage

from .serializers import StudentAttemptMonitoringSerializer


class ExamMonitoringView(APIView):
    permission_classes = [IsAuthenticated]

    DEFAULT_PAGE_SIZE = 20
    MAX_PAGE_SIZE = 100

    def get(self, request, exam_id):
        user = request.user

        if not user.is_active:
            raise PermissionDenied("Account is inactive.")

        if user.role not in ("teacher", "admin"):
            raise PermissionDenied(
                "Only teachers and administrators can monitor exams."
            )

        exam = Exam.objects.select_related("owner").filter(pk=exam_id).first()

        if exam is None or (
            user.role == "teacher" and exam.owner_id != user.id
        ):
            raise AppError("not_found", "Экзамен не найден.", 404)

        try:
            publication = exam.publication
        except ExamPublication.DoesNotExist:
            raise AppError(
                "exam_not_published",
                "Мониторинг доступен только для опубликованного экзамена.",
                409,
            )

        assignments = (
            ExamAssignment.objects
            .filter(publication__exam=exam)
            .select_related("student", "publication")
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
            .order_by(
                "student__last_name",
                "student__first_name",
                "student__username",
            )
        )

        total_students = assignments.count()
        not_started_count = assignments.filter(
            attempt__isnull=True
        ).count()
        in_progress_count = assignments.filter(
            attempt__status=Attempt.Status.IN_PROGRESS
        ).count()
        submitted_count = assignments.filter(
            attempt__status=Attempt.Status.SUBMITTED
        ).count()
        graded_count = assignments.filter(
            attempt__status=Attempt.Status.GRADED
        ).count()
        published_count = assignments.filter(
            attempt__status=Attempt.Status.PUBLISHED
        ).count()

        filtered_assignments = assignments

        search = request.query_params.get("search", "").strip()

        if search:
            filtered_assignments = filtered_assignments.filter(
                Q(student__username__icontains=search)
                | Q(student__first_name__icontains=search)
                | Q(student__last_name__icontains=search)
            )

        selected_status = request.query_params.get("status", "").strip()

        valid_statuses = {
            "not_started",
            *[choice[0] for choice in Attempt.Status.choices],
        }

        if selected_status:
            if selected_status not in valid_statuses:
                raise ValidationError({
                    "status": "Invalid status filter."
                })

            if selected_status == "not_started":
                filtered_assignments = filtered_assignments.filter(
                    attempt__isnull=True
                )
            else:
                filtered_assignments = filtered_assignments.filter(
                    attempt__status=selected_status
                )

        presence = request.query_params.get("presence", "").strip()

        if presence:
            if presence not in ("online", "offline"):
                raise ValidationError({
                    "presence": "Invalid presence filter."
                })

            all_student_ids = list(
                filtered_assignments.values_list("student_id", flat=True)
            )
            online_ids = get_online_student_ids(exam.id, all_student_ids)

            if presence == "online":
                filtered_assignments = filtered_assignments.filter(
                    student_id__in=online_ids,
                )
            else:
                filtered_assignments = filtered_assignments.exclude(
                    student_id__in=online_ids,
                )

        try:
            page_size = int(
                request.query_params.get(
                    "page_size",
                    self.DEFAULT_PAGE_SIZE,
                )
            )
        except (TypeError, ValueError):
            raise ValidationError({
                "page_size": "Page size must be an integer."
            })

        if page_size < 1 or page_size > self.MAX_PAGE_SIZE:
            raise ValidationError({
                "page_size": (
                    f"Page size must be between 1 and "
                    f"{self.MAX_PAGE_SIZE}."
                )
            })

        paginator = Paginator(filtered_assignments, page_size)

        page_number = request.query_params.get("page", "1")

        try:
            page_obj = paginator.page(page_number)
        except (PageNotAnInteger, EmptyPage):
            raise ValidationError({
                "page": "Invalid page number."
            })
        online_student_ids = get_online_student_ids(
            exam.id,
            [
                assignment.student_id
                for assignment in page_obj.object_list
            ],
        )
        total_questions = publication.questions.count()
        rows = []

        for assignment in page_obj.object_list:
            student = assignment.student

            try:
                attempt = assignment.attempt
            except Attempt.DoesNotExist:
                attempt = None

            if attempt is None:
                answered_questions = 0
                status_value = "not_started"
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

                status_value = attempt.status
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
                "attempt_id": attempt.id if attempt else None,
                "student_id": student.id,
                "username": student.username,
                "first_name": student.first_name,
                "last_name": student.last_name,
                "status": status_value,
                "started_at": started_at,
                "deadline_at": deadline_at,
                "finished_at": finished_at,
                "finish_reason": finish_reason,
                "answered_questions": answered_questions,
                "total_questions": total_questions,
                "progress_percent": progress_percent,
                "event_version": event_version,
                "assigned_at": assignment.assigned_at,
                "is_online": student.id in online_student_ids,
            })

        serializer = StudentAttemptMonitoringSerializer(
            rows,
            many=True,
        )

        return Response({
            "exam": {
                "id": str(exam.id),
                "name": exam.name,
                "status": exam.status,
                "total_questions": total_questions,
                "opens_at": publication.opens_at,
                "closes_at": publication.closes_at,
                "stage": publication_stage(publication),
                "server_now": timezone.now(),
            },
            "statistics": {
                "total_students": total_students,
                "not_started": not_started_count,
                "in_progress": in_progress_count,
                "submitted": submitted_count,
                "graded": graded_count,
                "published": published_count,
            },
            "pagination": {
                "count": paginator.count,
                "page": page_obj.number,
                "page_size": page_size,
                "total_pages": paginator.num_pages,
                "next_page": (
                    page_obj.next_page_number()
                    if page_obj.has_next()
                    else None
                ),
                "previous_page": (
                    page_obj.previous_page_number()
                    if page_obj.has_previous()
                    else None
                ),
            },
            "students": serializer.data,
        })