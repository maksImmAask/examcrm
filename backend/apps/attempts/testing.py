import uuid
from datetime import timedelta
from types import SimpleNamespace

from django.utils import timezone

from apps.exams.models import (
    Exam,
    ExamAssignment,
    ExamPublication,
    PublishedOption,
    PublishedQuestion,
)
from apps.users.models import User


def make_user(username, role, **extra):
    return User.objects.create_user(
        username=username,
        password="test-password",
        role=role,
        **extra,
    )


def new_key():
    return str(uuid.uuid4())


def build_published_exam(
    owner,
    students,
    *,
    opens_at=None,
    closes_at=None,
    duration_minutes=60,
    pass_percent=60,
    choice_points=5,
    text_points=5,
    with_text=True,
    with_multiple=False,
    multiple_points=4,
):
    now = timezone.now()
    opens_at = opens_at or now - timedelta(minutes=10)
    closes_at = closes_at or now + timedelta(hours=2)

    exam = Exam.objects.create(
        owner=owner,
        name="Тестовый экзамен",
        instructions="Инструкция",
        opens_at=opens_at,
        closes_at=closes_at,
        duration_minutes=duration_minutes,
        pass_percent=pass_percent,
        status=Exam.Status.PUBLISHED,
        published_at=now,
    )

    publication = ExamPublication.objects.create(
        exam=exam,
        name=exam.name,
        instructions=exam.instructions,
        opens_at=opens_at,
        closes_at=closes_at,
        duration_minutes=duration_minutes,
        pass_percent=pass_percent,
    )

    position = 1

    choice = PublishedQuestion.objects.create(
        publication=publication,
        title="Сколько будет 2 + 2?",
        question_type="single_choice",
        position=position,
        points=choice_points,
    )
    correct = PublishedOption.objects.create(
        question=choice,
        text="4",
        is_correct=True,
        order=1,
    )
    wrong = PublishedOption.objects.create(
        question=choice,
        text="5",
        is_correct=False,
        order=2,
    )

    multiple = None
    multiple_options = []

    if with_multiple:
        position += 1
        multiple = PublishedQuestion.objects.create(
            publication=publication,
            title="Выберите чётные числа",
            question_type="multiple_choice",
            position=position,
            points=multiple_points,
        )
        for order, (text, is_correct) in enumerate(
            [("2", True), ("4", True), ("5", False)],
            start=1,
        ):
            multiple_options.append(
                PublishedOption.objects.create(
                    question=multiple,
                    text=text,
                    is_correct=is_correct,
                    order=order,
                )
            )

    text = None

    if with_text:
        position += 1
        text = PublishedQuestion.objects.create(
            publication=publication,
            title="Объясните решение",
            question_type="text",
            position=position,
            points=text_points,
        )

    assignments = {
        student.id: ExamAssignment.objects.create(
            publication=publication,
            student=student,
            source_group_ids=[],
        )
        for student in students
    }

    return SimpleNamespace(
        exam=exam,
        publication=publication,
        choice=choice,
        correct=correct,
        wrong=wrong,
        multiple=multiple,
        multiple_options=multiple_options,
        text=text,
        assignments=assignments,
    )
