from datetime import timedelta

from django.test import TestCase
from django.utils import timezone

from apps.audit.models import AuditLog
from apps.groups.models import StudyGroup
from apps.questions.models import Question, QuestionOption
from apps.users.models import User

from .models import (
    Exam,
    ExamGroup,
    ExamQuestion,
    ExamPublication,
    PublishedQuestion,
    PublishedOption,
    ExamAssignment,
)
from .services.publication import (
    ExamPublicationError,
    publish_exam,
)


class ExamPublicationServiceTests(TestCase):
    def setUp(self):
        now = timezone.now()

        self.teacher = User.objects.create_user(
            username="publication_teacher",
            password="test-password",
            role=User.Role.TEACHER,
        )

        self.other_teacher = User.objects.create_user(
            username="other_publication_teacher",
            password="test-password",
            role=User.Role.TEACHER,
        )

        self.student = User.objects.create_user(
            username="publication_student",
            password="test-password",
            role=User.Role.STUDENT,
        )

        self.group = StudyGroup.objects.create(
            name="Publication test group",
            teacher=self.teacher,
        )
        self.group.students.add(self.student)

        self.question = Question.objects.create(
            teacher=self.teacher,
            title="Сколько будет 2 + 2?",
            question_type=Question.QuestionType.SINGLE_CHOICE,
            points=5,
            explanation="Простой пример",
            is_active=True,
        )

        self.correct_option = QuestionOption.objects.create(
            question=self.question,
            text="4",
            is_correct=True,
            order=1,
        )

        self.wrong_option = QuestionOption.objects.create(
            question=self.question,
            text="5",
            is_correct=False,
            order=2,
        )

        self.exam = Exam.objects.create(
            owner=self.teacher,
            name="Publication test exam",
            instructions="Read carefully",
            opens_at=now + timedelta(hours=1),
            closes_at=now + timedelta(days=2),
            duration_minutes=60,
            pass_percent=60,
            status=Exam.Status.DRAFT,
        )

        ExamGroup.objects.create(
            exam=self.exam,
            group=self.group,
        )

        ExamQuestion.objects.create(
            exam=self.exam,
            question=self.question,
            position=1,
            points=5,
        )

    def test_publish_creates_immutable_snapshot_and_assignment(self):
        publication = publish_exam(
            exam_id=self.exam.id,
            user=self.teacher,
        )

        self.exam.refresh_from_db()

        self.assertEqual(self.exam.status, Exam.Status.PUBLISHED)
        self.assertEqual(self.exam.publication.id, publication.id)

        published_question = PublishedQuestion.objects.get(
            publication=publication,
        )

        self.assertEqual(
            published_question.title,
            "Сколько будет 2 + 2?",
        )
        self.assertEqual(published_question.points, 5)

        published_options = list(
            PublishedOption.objects.filter(
                question=published_question,
            ).order_by("order")
        )

        self.assertEqual(len(published_options), 2)
        self.assertEqual(published_options[0].text, "4")
        self.assertTrue(published_options[0].is_correct)
        self.assertEqual(published_options[1].text, "5")
        self.assertFalse(published_options[1].is_correct)

        assignment = ExamAssignment.objects.get(
            publication=publication,
            student=self.student,
        )

        self.assertEqual(assignment.student, self.student)
        self.assertIn(self.group.id, assignment.source_group_ids)

        audit_entry = AuditLog.objects.get(
            action="exam.published",
            object_id=str(self.exam.id),
        )

        self.assertEqual(audit_entry.user, self.teacher)
        self.assertEqual(
            audit_entry.old_data["status"],
            Exam.Status.DRAFT,
        )
        self.assertEqual(
            audit_entry.new_data["status"],
            Exam.Status.PUBLISHED,
        )
        self.assertEqual(
            audit_entry.new_data["publication_id"],
            str(publication.id),
        )

    def test_published_snapshot_does_not_change_with_source_question(self):
        publication = publish_exam(
            exam_id=self.exam.id,
            user=self.teacher,
        )

        published_question = PublishedQuestion.objects.get(
            publication=publication,
        )

        published_option = PublishedOption.objects.get(
            question=published_question,
            order=1,
        )

        self.question.title = "Изменённый вопрос"
        self.question.save(update_fields=["title"])

        self.correct_option.text = "Изменённый вариант"
        self.correct_option.save(update_fields=["text"])

        published_question.refresh_from_db()
        published_option.refresh_from_db()

        self.assertEqual(
            published_question.title,
            "Сколько будет 2 + 2?",
        )
        self.assertEqual(published_option.text, "4")

    def test_repeated_publication_does_not_duplicate_audit(self):
        first_publication = publish_exam(
            exam_id=self.exam.id,
            user=self.teacher,
        )

        second_publication = publish_exam(
            exam_id=self.exam.id,
            user=self.teacher,
        )

        self.assertEqual(first_publication.id, second_publication.id)

        audit_count = AuditLog.objects.filter(
            action="exam.published",
            object_id=str(self.exam.id),
        ).count()

        self.assertEqual(audit_count, 1)

    def test_other_teacher_cannot_publish_exam(self):
        with self.assertRaises(ExamPublicationError):
            publish_exam(
                exam_id=self.exam.id,
                user=self.other_teacher,
            )

        self.assertFalse(
            ExamPublication.objects.filter(exam=self.exam).exists()
        )

        self.assertFalse(
            AuditLog.objects.filter(
                action="exam.published",
                object_id=str(self.exam.id),
            ).exists()
        )
class ExamCreationAuditAPITests(TestCase):
    def setUp(self):
        from rest_framework.test import APIClient
        from apps.users.models import User

        self.client = APIClient()
        self.teacher = User.objects.create_user(
            username="exam_creation_teacher",
            password="test-password",
            role="teacher",
        )
        self.client.force_authenticate(user=self.teacher)

    def test_create_exam_creates_audit_entry(self):
        from datetime import timedelta
        from rest_framework import status
        from django.utils import timezone

        now = timezone.now()

        payload = {
            "name": "API audit test exam",
            "instructions": "Test instructions",
            "opens_at": (now + timedelta(days=1)).isoformat(),
            "closes_at": (now + timedelta(days=2)).isoformat(),
            "duration_minutes": 60,
            "pass_percent": 60,
        }

        response = self.client.post(
            "/api/v1/exams/",
            payload,
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_201_CREATED,
            response.data,
        )

        exam_id = response.data["id"]

        audit_entry = AuditLog.objects.get(
            action="exam.created",
            object_id=str(exam_id),
        )

        self.assertEqual(audit_entry.user, self.teacher)
        self.assertEqual(
            audit_entry.new_data["name"],
            "API audit test exam",
        )
        self.assertEqual(
            audit_entry.new_data["status"],
            Exam.Status.DRAFT,
        )
class ExamPublicationAPIAccessTests(TestCase):
    def setUp(self):
        from datetime import timedelta

        from rest_framework.test import APIClient

        self.client = APIClient()

        self.teacher = User.objects.create_user(
            username="publication_api_teacher",
            password="test-password",
            role=User.Role.TEACHER,
        )

        self.other_teacher = User.objects.create_user(
            username="publication_api_other_teacher",
            password="test-password",
            role=User.Role.TEACHER,
        )

        self.admin = User.objects.create_user(
            username="publication_api_admin",
            password="test-password",
            role=User.Role.ADMIN,
        )

        self.now = timezone.now()

        self.exam = Exam.objects.create(
            owner=self.teacher,
            name="API publication access test",
            instructions="Test instructions",
            opens_at=self.now + timedelta(hours=1),
            closes_at=self.now + timedelta(days=1),
            duration_minutes=60,
            pass_percent=60,
            status=Exam.Status.PUBLISHED,
        )

        self.publication = ExamPublication.objects.create(
            exam=self.exam,
            name=self.exam.name,
            instructions=self.exam.instructions,
            opens_at=self.exam.opens_at,
            closes_at=self.exam.closes_at,
            duration_minutes=self.exam.duration_minutes,
            pass_percent=self.exam.pass_percent,
        )

        self.url = (
            f"/api/v1/exam-publications/{self.publication.id}/"
        )

    def test_teacher_can_view_own_publication(self):
        self.client.force_authenticate(user=self.teacher)

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            str(response.data["id"]),
            str(self.publication.id),
        )

    def test_teacher_cannot_view_other_teacher_publication(self):
        self.client.force_authenticate(user=self.other_teacher)

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 404)

    def test_admin_can_view_any_publication(self):
        self.client.force_authenticate(user=self.admin)

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)

    def test_teacher_publication_list_contains_only_own_publications(self):
        from datetime import timedelta

        other_exam = Exam.objects.create(
            owner=self.other_teacher,
            name="Other teacher exam",
            instructions="Other instructions",
            opens_at=self.now + timedelta(hours=1),
            closes_at=self.now + timedelta(days=1),
            duration_minutes=60,
            pass_percent=60,
            status=Exam.Status.PUBLISHED,
        )

        ExamPublication.objects.create(
            exam=other_exam,
            name=other_exam.name,
            instructions=other_exam.instructions,
            opens_at=other_exam.opens_at,
            closes_at=other_exam.closes_at,
            duration_minutes=60,
            pass_percent=60,
        )

        self.client.force_authenticate(user=self.teacher)

        response = self.client.get(
            "/api/v1/exam-publications/"
        )

        self.assertEqual(response.status_code, 200)

        publication_ids = [
            str(item["id"])
            for item in response.data["results"]
        ]

        self.assertEqual(
            publication_ids,
            [str(self.publication.id)],
        )