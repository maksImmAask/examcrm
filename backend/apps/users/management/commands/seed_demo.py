from datetime import timedelta

from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from apps.exams.models import Exam, ExamGroup, ExamQuestion
from apps.exams.services.publication import publish_exam
from apps.groups.models import StudyGroup
from apps.questions.models import Question, QuestionOption
from apps.users.models import User


DEMO_PASSWORD = "demo12345"

USERS = [
    ("admin", User.Role.ADMIN, "Админ", "Демо"),
    ("teacher1", User.Role.TEACHER, "Анна", "Иванова"),
    ("teacher2", User.Role.TEACHER, "Борис", "Петров"),
    ("student1", User.Role.STUDENT, "Вика", "Смирнова"),
    ("student2", User.Role.STUDENT, "Глеб", "Кузнецов"),
    ("student3", User.Role.STUDENT, "Дина", "Попова"),
]


class Command(BaseCommand):
    help = "Загружает воспроизводимые демоданные."

    def add_arguments(self, parser):
        parser.add_argument(
            "--opens-in",
            type=int,
            default=1,
            help="Через сколько минут откроется демоэкзамен.",
        )
        parser.add_argument(
            "--duration",
            type=int,
            default=30,
            help="Длительность попытки в минутах.",
        )

    @transaction.atomic
    def handle(self, *args, **options):
        users = {}

        for username, role, first_name, last_name in USERS:
            user, created = User.objects.get_or_create(
                username=username,
                defaults={
                    "role": role,
                    "first_name": first_name,
                    "last_name": last_name,
                    "is_staff": role == User.Role.ADMIN,
                    "is_superuser": role == User.Role.ADMIN,
                },
            )

            if created:
                user.set_password(DEMO_PASSWORD)
                user.save(update_fields=["password"])

            users[username] = user

        teacher = users["teacher1"]

        group_a, _ = StudyGroup.objects.get_or_create(
            name="Демо-группа А",
            defaults={"teacher": teacher},
        )
        group_b, _ = StudyGroup.objects.get_or_create(
            name="Демо-группа Б",
            defaults={"teacher": users["teacher2"]},
        )

        group_b.teachers.add(teacher)
        group_a.students.add(users["student1"], users["student2"])
        group_b.students.add(users["student2"], users["student3"])

        single = self.question(
            teacher,
            "Сколько будет 2 + 2?",
            Question.QuestionType.SINGLE_CHOICE,
            [("3", False), ("4", True), ("5", False)],
        )
        multiple = self.question(
            teacher,
            "Выберите чётные числа",
            Question.QuestionType.MULTIPLE_CHOICE,
            [("2", True), ("3", False), ("4", True), ("7", False)],
        )
        text = self.question(
            teacher,
            "Объясните, что такое транзакция в базе данных",
            Question.QuestionType.TEXT,
            [],
        )

        if Exam.objects.filter(name="Демоэкзамен", owner=teacher).exists():
            self.stdout.write("Демоэкзамен уже существует, пропускаю.")
        else:
            now = timezone.now()
            opens_at = now + timedelta(minutes=max(options["opens_in"], 1))

            exam = Exam.objects.create(
                owner=teacher,
                name="Демоэкзамен",
                instructions="Ответьте на все вопросы. Время ограничено.",
                opens_at=opens_at,
                closes_at=opens_at + timedelta(hours=2),
                duration_minutes=options["duration"],
                pass_percent=60,
            )
            ExamGroup.objects.create(exam=exam, group=group_a)
            ExamGroup.objects.create(exam=exam, group=group_b)

            for position, (question, points) in enumerate(
                [(single, 2), (multiple, 3), (text, 5)],
                start=1,
            ):
                ExamQuestion.objects.create(
                    exam=exam,
                    question=question,
                    position=position,
                    points=points,
                )

            publish_exam(exam.id, user=teacher)

            self.stdout.write(
                f"Демоэкзамен опубликован, откроется в {timezone.localtime(opens_at):%H:%M}."
            )

        self.stdout.write(self.style.SUCCESS("Демоданные готовы."))
        self.stdout.write(f"Пароль всех демопользователей: {DEMO_PASSWORD}")
        self.stdout.write("Логины: " + ", ".join(name for name, *_ in USERS))

    def question(self, teacher, title, question_type, options):
        question, created = Question.objects.get_or_create(
            teacher=teacher,
            title=title,
            defaults={"question_type": question_type},
        )

        if created:
            for order, (text, is_correct) in enumerate(options, start=1):
                QuestionOption.objects.create(
                    question=question,
                    text=text,
                    is_correct=is_correct,
                    order=order,
                )

        return question
