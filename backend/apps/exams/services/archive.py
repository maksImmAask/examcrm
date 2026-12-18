from django.db import transaction
from django.utils import timezone

from apps.attempts.models import Attempt
from apps.audit.services import log_action
from apps.results.models import ExamResult
from config.api import AppError

from ..models import Exam


@transaction.atomic
def archive_exam(exam_id, user, request=None):
    exam = (
        Exam.objects
        .select_for_update(of=("self",))
        .select_related("publication")
        .get(pk=exam_id)
    )

    if exam.status == Exam.Status.ARCHIVED:
        return exam

    if exam.status != Exam.Status.PUBLISHED:
        raise AppError(
            "exam_locked",
            "Архивировать можно только опубликованный экзамен.",
            409,
        )

    now = timezone.now()

    if now < exam.publication.closes_at:
        raise AppError(
            "exam_locked",
            "Архивировать экзамен можно только после закрытия окна.",
            409,
        )

    attempts = Attempt.objects.filter(
        assignment__publication=exam.publication,
    )

    if attempts.filter(status=Attempt.Status.IN_PROGRESS).exists():
        raise AppError(
            "exam_locked",
            "У экзамена есть незавершённые попытки.",
            409,
        )

    unpublished = attempts.exclude(status=Attempt.Status.PUBLISHED).exists()
    unreleased = ExamResult.objects.filter(
        attempt__assignment__publication=exam.publication,
    ).exclude(status=ExamResult.Status.RELEASED).exists()

    if unpublished or unreleased:
        raise AppError(
            "exam_locked",
            "Сначала опубликуйте результаты всех попыток.",
            409,
        )

    exam.status = Exam.Status.ARCHIVED
    exam.archived_at = now
    exam.save(update_fields=["status", "archived_at", "updated_at"])

    log_action(
        action="exam.archived",
        instance=exam,
        user=user,
        request=request,
        old_data={"status": Exam.Status.PUBLISHED},
        new_data={
            "status": Exam.Status.ARCHIVED,
            "archived_at": now.isoformat(),
        },
    )

    return exam
