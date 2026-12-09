import uuid
from datetime import timedelta

from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from apps.users.models import User
from apps.exams.models import Exam, ExamPublication, ExamAssignment
from apps.attempts.models import Attempt
from apps.results.models import ExamResult


class StudentExamListAPITests(TestCase):

    def setUp(self):
        now = timezone.now()

        self.teacher = User.objects.create_user(
            username="student_exam_teacher",
            password="test-password",
            role=User.Role.TEACHER,
        )

        self.student = User.objects.create_user(
            username="student_exam_student",
            password="test-password",
            role=User.Role.STUDENT,
        )

        self.other_student = User.objects.create_user(
            username="student_exam_other",
            password="test-password",
            role=User.Role.STUDENT,
        )

        self.exam = Exam.objects.create(
            owner=self.teacher,
            name="Student exam test",
            instructions="Exam instructions",
            opens_at=now - timedelta(minutes=5),
            closes_at=now + timedelta(hours=2),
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

        self.assignment = ExamAssignment.objects.create(
            publication=self.publication,
            student=self.student,
            source_group_ids=[],
        )

        self.client = APIClient()
        self.client.force_authenticate(user=self.student)

        self.url = "/api/v1/student/exams/"

    def create_attempt(self, assignment=None, status=Attempt.Status.IN_PROGRESS):
        now = timezone.now()

        attempt = Attempt.objects.create(
            assignment=assignment or self.assignment,
            status=status,
            started_at=now - timedelta(minutes=10),
            deadline_at=now + timedelta(minutes=50),
            finished_at=now if status == Attempt.Status.SUBMITTED else None,
            finalized_at=now if status == Attempt.Status.SUBMITTED else None,
            finish_reason=(
                Attempt.FinishReason.MANUAL
                if status == Attempt.Status.SUBMITTED
                else None
            ),
        )

        return attempt

    def test_student_sees_only_own_assigned_exams(self):
        ExamAssignment.objects.create(
            publication=self.publication,
            student=self.other_student,
            source_group_ids=[],
        )

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 1)
        self.assertEqual(
            response.data[0]["id"],
            str(self.assignment.id),
        )

    def test_unassigned_exam_is_not_visible(self):
        self.assignment.delete()

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, [])

    def test_student_sees_available_exam(self):
        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data[0]["exam_status"], "available")
        self.assertIsNone(response.data[0]["attempt_id"])

    def test_student_sees_upcoming_exam(self):
        self.publication.opens_at = timezone.now() + timedelta(hours=1)
        self.publication.closes_at = timezone.now() + timedelta(hours=3)
        self.publication.save(update_fields=["opens_at", "closes_at"])

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data[0]["exam_status"], "upcoming")

    def test_student_sees_closed_exam(self):
        now = timezone.now()

        self.publication.opens_at = now - timedelta(hours=3)
        self.publication.closes_at = now - timedelta(hours=1)
        self.publication.save(update_fields=["opens_at", "closes_at"])

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data[0]["exam_status"], "closed")

    def test_student_sees_in_progress_attempt(self):
        attempt = self.create_attempt()

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data[0]["exam_status"], "in_progress")
        self.assertEqual(response.data[0]["attempt_id"], attempt.id)
        self.assertEqual(
            response.data[0]["attempt_status"],
            Attempt.Status.IN_PROGRESS,
        )
        self.assertIsNotNone(response.data[0]["deadline_at"])

    def test_student_sees_submitted_attempt(self):
        attempt = self.create_attempt(
            status=Attempt.Status.SUBMITTED,
        )

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data[0]["exam_status"], "submitted")
        self.assertEqual(response.data[0]["attempt_id"], attempt.id)

    def test_unreleased_result_is_not_visible(self):
        attempt = self.create_attempt(
            status=Attempt.Status.SUBMITTED,
        )

        ExamResult.objects.create(
            attempt=attempt,
            total_points=10,
            earned_points=8,
            percentage=80,
            is_passed=True,
            status=ExamResult.Status.PENDING,
        )

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        self.assertIsNone(response.data[0]["result"])

    def test_released_result_is_visible(self):
        attempt = self.create_attempt(
            status=Attempt.Status.SUBMITTED,
        )

        ExamResult.objects.create(
            attempt=attempt,
            total_points=10,
            earned_points=8,
            percentage=80,
            is_passed=True,
            status=ExamResult.Status.RELEASED,
            released_at=timezone.now(),
        )

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)

        result = response.data[0]["result"]

        self.assertIsNotNone(result)
        self.assertEqual(result["earned_points"], "8.00")
        self.assertEqual(result["percentage"], "80.00")
        self.assertTrue(result["is_passed"])

    def test_teacher_cannot_access_student_exam_list(self):
        self.client.force_authenticate(user=self.teacher)

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 403)

    def test_unauthenticated_user_cannot_access_student_exam_list(self):
        self.client.force_authenticate(user=None)

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 401)

    def test_response_does_not_expose_correct_answers_or_internal_fields(self):
        self.create_attempt(
            status=Attempt.Status.SUBMITTED,
        )

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)

        item = response.data[0]

        self.assertNotIn("is_correct", item)
        self.assertNotIn("correct_answer", item)
        self.assertNotIn("source_group_ids", item)
        self.assertNotIn("event_version", item)