from decimal import Decimal, ROUND_HALF_UP

from django.db import transaction
from django.utils import timezone

from apps.answers.models import Answer
from apps.exams.models import PublishedQuestion

from apps.audit.services import log_action
from apps.monitoring.events import schedule_attempt_event
from config.api import AppError

from .models import Grade


MAX_COMMENT_LENGTH = 2000


class GradingError(AppError):

    def __init__(self, code, detail, status_code=400, meta=None):
        super().__init__(code, detail, status_code, meta)
        self.code = code
        self.detail = detail


def compare_answer_with_key(answer, question):
    value = answer.value

    correct_options = set(
        str(option.id)
        for option in question.options.filter(is_correct=True)
    )

    if question.question_type == "single_choice":
        return (
            isinstance(value, str)
            and {value} == correct_options
        )

    if question.question_type == "multiple_choice":
        if not isinstance(value, list):
            return False

        if not all(isinstance(item, str) for item in value):
            return False

        return set(value) == correct_options

    return False


def recalculate_result(result):
    from apps.results.models import ExamResult

    attempt = result.attempt
    publication = attempt.assignment.publication

    questions = PublishedQuestion.objects.filter(
        publication=publication,
    )

    total_points = sum(
        (Decimal(question.points) for question in questions),
        Decimal("0"),
    )

    grades = Grade.objects.filter(
        answer__attempt=attempt,
    )

    earned_points = sum(
        (grade.points_awarded for grade in grades),
        Decimal("0"),
    )

    has_pending_grades = grades.filter(
        status=Grade.Status.PENDING,
    ).exists()

    if total_points > 0:
        percentage = (
            earned_points / total_points * Decimal("100")
        ).quantize(
            Decimal("0.01"),
            rounding=ROUND_HALF_UP,
        )
    else:
        percentage = Decimal("0.00")

    result.total_points = total_points
    result.earned_points = earned_points
    result.percentage = percentage

    result.is_passed = (
        earned_points * 100
        >= total_points * Decimal(publication.pass_percent)
    )

    result.calculated_at = timezone.now()

    if result.status != ExamResult.Status.RELEASED:
        result.status = (
            ExamResult.Status.PENDING
            if has_pending_grades
            else ExamResult.Status.READY
        )

    result.save(
        update_fields=[
            "total_points",
            "earned_points",
            "percentage",
            "is_passed",
            "calculated_at",
            "status",
            "updated_at",
        ]
    )

    return result


@transaction.atomic
def grade_submitted_attempt(attempt_id):
    from apps.attempts.models import Attempt
    from apps.results.models import ExamResult

    attempt = (
        Attempt.objects
        .select_for_update(of=("self",))
        .select_related(
            "assignment__publication",
        )
        .filter(pk=attempt_id)
        .first()
    )

    if attempt is None:
        raise GradingError(
            "attempt_not_found",
            "Попытка экзамена не найдена.",
            404,
        )

    if attempt.status == Attempt.Status.IN_PROGRESS:
        raise GradingError(
            "attempt_not_submitted",
            "Нельзя оценить незавершённую попытку.",
            409,
        )

    result, _ = ExamResult.objects.get_or_create(
        attempt=attempt,
    )

    result = ExamResult.objects.select_for_update().get(
        pk=result.pk,
    )

    if result.status == ExamResult.Status.RELEASED:
        return result

    publication = attempt.assignment.publication

    questions = PublishedQuestion.objects.filter(
        publication=publication,
    ).prefetch_related("options")

    answers = Answer.objects.filter(
        attempt=attempt,
    ).select_related("question")

    answers_by_question = {
        answer.question_id: answer
        for answer in answers
    }

    now = timezone.now()

    for question in questions:
        answer = answers_by_question.get(question.id)

        if answer is None:
            continue

        max_points = Decimal(question.points)

        if question.question_type == "text":
            value = answer.value

            if value is None or not str(value).strip():
                Grade.objects.get_or_create(
                    answer=answer,
                    defaults={
                        "points_awarded": Decimal("0"),
                        "max_points": max_points,
                        "is_correct": False,
                        "status": Grade.Status.COMPLETED,
                        "grading_type": Grade.GradingType.AUTOMATIC,
                        "graded_at": now,
                    },
                )
            else:
                Grade.objects.get_or_create(
                    answer=answer,
                    defaults={
                        "points_awarded": Decimal("0"),
                        "max_points": max_points,
                        "is_correct": None,
                        "status": Grade.Status.PENDING,
                        "grading_type": Grade.GradingType.MANUAL,
                    },
                )

            continue

        is_correct = compare_answer_with_key(
            answer,
            question,
        )

        points_awarded = (
            max_points if is_correct else Decimal("0")
        )

        Grade.objects.update_or_create(
            answer=answer,
            defaults={
                "points_awarded": points_awarded,
                "max_points": max_points,
                "is_correct": is_correct,
                "status": Grade.Status.COMPLETED,
                "grading_type": Grade.GradingType.AUTOMATIC,
                "graded_by": None,
                "graded_at": now,
            },
        )

    return recalculate_result(result)


def can_review_attempt(user, attempt):
    if not user.is_active:
        return False

    if user.role == "admin":
        return True

    return (
        user.role == "teacher"
        and attempt.assignment.publication.exam.owner_id == user.id
    )


def lock_attempt(attempt_id):
    from apps.attempts.models import Attempt

    return (
        Attempt.objects
        .select_for_update(of=("self",))
        .select_related(
            "assignment__publication__exam",
            "assignment__student",
        )
        .filter(pk=attempt_id)
        .first()
    )


def lock_attempt_for_reviewer(attempt_id, user):
    attempt = lock_attempt(attempt_id)

    if attempt is None or not can_review_attempt(user, attempt):
        raise GradingError("not_found", "Попытка не найдена.", 404)

    return attempt


def grade_snapshot(grade):
    return {
        "current_revision": grade.revision,
        "score": int(grade.points_awarded),
        "comment": grade.feedback,
        "status": grade.status,
    }


def apply_manual_grade(attempt, grade, reviewer, points, comment, request=None):
    from apps.attempts.models import Attempt
    from apps.results.models import ExamResult

    old_data = grade_snapshot(grade)

    grade.points_awarded = points
    grade.feedback = comment
    grade.status = Grade.Status.COMPLETED
    grade.graded_by = reviewer
    grade.graded_at = timezone.now()
    grade.is_correct = points == grade.max_points
    grade.revision += 1

    grade.save(
        update_fields=[
            "points_awarded",
            "feedback",
            "status",
            "graded_by",
            "graded_at",
            "is_correct",
            "revision",
            "updated_at",
        ]
    )

    result = ExamResult.objects.select_for_update().get(attempt=attempt)
    result = recalculate_result(result)

    if (
        attempt.status == Attempt.Status.SUBMITTED
        and result.status == ExamResult.Status.READY
    ):
        attempt.status = Attempt.Status.GRADED
        attempt.event_version += 1
        attempt.save(
            update_fields=["status", "event_version", "updated_at"]
        )

        schedule_attempt_event(
            attempt.id,
            "attempt.graded",
            {"status": attempt.status},
        )

    log_action(
        action="grade.updated",
        instance=grade,
        user=reviewer,
        request=request,
        old_data=old_data,
        new_data={
            "attempt_id": str(attempt.id),
            "question_id": str(grade.answer.question_id),
            **grade_snapshot(grade),
        },
    )

    return grade, result


def validate_score(score, max_points):
    if isinstance(score, bool) or not isinstance(score, int):
        raise GradingError(
            "invalid_grade",
            "Балл должен быть целым числом.",
            400,
        )

    if score < 0 or Decimal(score) > max_points:
        raise GradingError(
            "invalid_grade",
            f"Балл должен быть от 0 до {int(max_points)}.",
            400,
        )

    return Decimal(score)


def validate_comment(comment):
    if comment is None:
        return ""

    if not isinstance(comment, str):
        raise GradingError(
            "invalid_grade",
            "Комментарий должен быть строкой.",
            400,
        )

    if len(comment) > MAX_COMMENT_LENGTH:
        raise GradingError(
            "invalid_grade",
            f"Комментарий не должен превышать {MAX_COMMENT_LENGTH} символов.",
            400,
        )

    return comment


@transaction.atomic
def grade_answer(
    attempt_id,
    question_id,
    reviewer,
    score,
    comment,
    base_revision,
    request=None,
):
    from apps.attempts.models import Attempt

    if (
        isinstance(base_revision, bool)
        or not isinstance(base_revision, int)
        or base_revision < 0
    ):
        raise GradingError(
            "validation_error",
            "base_revision должен быть целым неотрицательным числом.",
            400,
        )

    attempt = lock_attempt_for_reviewer(attempt_id, reviewer)

    if attempt.status == Attempt.Status.IN_PROGRESS:
        raise GradingError(
            "attempt_not_submitted",
            "Попытка ещё не сдана.",
            409,
        )

    if attempt.status == Attempt.Status.PUBLISHED:
        raise GradingError(
            "result_already_published",
            "Опубликованный результат нельзя изменить.",
            409,
        )

    if not attempt.assignment.publication.questions.filter(
        pk=question_id,
    ).exists():
        raise GradingError("not_found", "Вопрос не найден.", 404)

    grade = (
        Grade.objects
        .select_for_update(of=("self",))
        .select_related("answer", "answer__question")
        .filter(
            answer__attempt=attempt,
            answer__question_id=question_id,
        )
        .first()
    )

    if (
        grade is None
        or grade.grading_type != Grade.GradingType.MANUAL
        or grade.answer.question.question_type != "text"
    ):
        raise GradingError(
            "invalid_grade",
            "Ручная оценка доступна только для непустых текстовых ответов.",
            400,
        )

    if grade.revision != base_revision:
        raise GradingError(
            "grade_conflict",
            "Оценка уже изменена другим проверяющим.",
            409,
            grade_snapshot(grade),
        )

    points = validate_score(score, grade.max_points)
    comment = validate_comment(comment)

    return apply_manual_grade(
        attempt,
        grade,
        reviewer,
        points,
        comment,
        request=request,
    )


def release_locked_attempt(attempt, user, request=None, incomplete_code="grading_incomplete"):
    from apps.attempts.models import Attempt
    from apps.results.models import ExamResult

    if attempt.status == Attempt.Status.IN_PROGRESS:
        raise GradingError(
            "attempt_not_submitted",
            "Попытка ещё не сдана.",
            409,
        )

    result = (
        ExamResult.objects
        .select_for_update()
        .filter(attempt=attempt)
        .first()
    )

    if result is None:
        raise GradingError(
            incomplete_code,
            "Результат ещё не рассчитан.",
            409,
        )

    if result.status == ExamResult.Status.RELEASED:
        return result

    if result.status != ExamResult.Status.READY:
        raise GradingError(
            incomplete_code,
            "Сначала необходимо завершить проверку всех ответов.",
            409,
        )

    result.status = ExamResult.Status.RELEASED
    result.released_at = timezone.now()
    result.released_by = user
    result.save(
        update_fields=[
            "status",
            "released_at",
            "released_by",
            "updated_at",
        ]
    )

    attempt.status = Attempt.Status.PUBLISHED
    attempt.event_version += 1
    attempt.save(update_fields=["status", "event_version", "updated_at"])

    log_action(
        action="result.published",
        instance=result,
        user=user,
        request=request,
        old_data={"status": ExamResult.Status.READY},
        new_data={
            "status": ExamResult.Status.RELEASED,
            "attempt_id": str(attempt.id),
            "earned_points": str(result.earned_points),
            "total_points": str(result.total_points),
            "is_passed": result.is_passed,
        },
    )

    schedule_attempt_event(
        attempt.id,
        "result.published",
        {"status": attempt.status},
    )

    return result


@transaction.atomic
def publish_attempt_result(attempt_id, user, request=None):
    attempt = lock_attempt_for_reviewer(attempt_id, user)
    return release_locked_attempt(attempt, user, request=request)


@transaction.atomic
def grade_text_answer(
    grade_id,
    teacher,
    points_awarded,
    feedback="",
):
    from apps.results.models import ExamResult

    attempt_id = (
        Grade.objects
        .filter(pk=grade_id)
        .values_list("answer__attempt_id", flat=True)
        .first()
    )

    if attempt_id is None:
        raise GradingError(
            "grade_not_found",
            "Оценка не найдена.",
            404,
        )

    attempt = lock_attempt(attempt_id)

    grade = (
        Grade.objects
        .select_for_update(of=("self",))
        .select_related("answer", "answer__question")
        .get(pk=grade_id)
    )

    exam = attempt.assignment.publication.exam

    if exam.owner_id != teacher.id:
        raise GradingError(
            "permission_denied",
            "Только владелец экзамена может проверять ответы.",
            403,
        )

    if grade.answer.question.question_type != "text":
        raise GradingError(
            "not_text_question",
            "Ручная проверка доступна только для текстовых вопросов.",
            400,
        )

    result = ExamResult.objects.get(attempt=attempt)

    if result.status == ExamResult.Status.RELEASED:
        raise GradingError(
            "result_already_released",
            "Опубликованный результат нельзя изменить.",
            409,
        )

    if grade.status != Grade.Status.PENDING:
        raise GradingError(
            "grade_already_completed",
            "Этот ответ уже проверен.",
            409,
        )

    points_awarded = Decimal(str(points_awarded))

    if points_awarded < 0 or points_awarded > grade.max_points:
        raise GradingError(
            "invalid_points",
            f"Баллы должны быть от 0 до {grade.max_points}.",
            400,
        )

    if len(feedback) > MAX_COMMENT_LENGTH:
        raise GradingError(
            "feedback_too_long",
            f"Комментарий не должен превышать {MAX_COMMENT_LENGTH} символов.",
            400,
        )

    _, result = apply_manual_grade(
        attempt,
        grade,
        teacher,
        points_awarded,
        feedback,
    )

    return result


@transaction.atomic
def release_exam_result(result_id, teacher):
    from apps.results.models import ExamResult

    attempt_id = (
        ExamResult.objects
        .filter(pk=result_id)
        .values_list("attempt_id", flat=True)
        .first()
    )

    if attempt_id is None:
        raise GradingError(
            "result_not_found",
            "Результат не найден.",
            404,
        )

    attempt = lock_attempt(attempt_id)

    if attempt.assignment.publication.exam.owner_id != teacher.id:
        raise GradingError(
            "permission_denied",
            "Только владелец экзамена может публиковать результат.",
            403,
        )

    return release_locked_attempt(
        attempt,
        teacher,
        incomplete_code="result_not_ready",
    )
