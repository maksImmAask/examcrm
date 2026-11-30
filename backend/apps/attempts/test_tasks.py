from datetime import timedelta
from unittest.mock import patch

from django.test import TestCase
from django.utils import timezone

from apps.users.models import User
from apps.exams.models import Exam, ExamPublication, ExamAssignment

from .models import Attempt
from .tasks import finalize_expired_attempts


class FinalizeExpiredAttemptsTaskTests(TestCase):

    def setUp(self):
        now = timezone.now()

        self.teacher = User.objects.create_user(
            username="task_teacher",
            password="test-password",
            role="teacher",
        )

        self.students = [
            User.objects.create_user(
                username=f"task_student_{index}",
                password="test-password",
                role="student",
            )
            for index in range(3)
        ]

        self.exam = Exam.objects.create(
            owner=self.teacher,
            name="Celery task test",
            status=Exam.Status.PUBLISHED,
        )

        self.publication = ExamPublication.objects.create(
            exam=self.exam,
            name="Celery task test",
            instructions="Test",
            opens_at=now - timedelta(hours=1),
            closes_at=now + timedelta(hours=2),
            duration_minutes=60,
            pass_percent=50,
        )

        self.assignments = [
            ExamAssignment.objects.create(
                publication=self.publication,
                student=student,
                source_group_ids=[],
            )
            for student in self.students
        ]

    def create_attempt(self, assignment, deadline):
        return Attempt.objects.create(
            assignment=assignment,
            status=Attempt.Status.IN_PROGRESS,
            started_at=deadline - timedelta(minutes=60),
            deadline_at=deadline,
        )

    def finalize_side_effect(self, attempt, now=None):
        attempt.status = Attempt.Status.SUBMITTED
        attempt.finished_at = attempt.deadline_at
        attempt.finalized_at = now or timezone.now()
        attempt.finish_reason = Attempt.FinishReason.TIMEOUT
        attempt.event_version += 1
        attempt.save(
            update_fields=[
                "status",
                "finished_at",
                "finalized_at",
                "finish_reason",
                "event_version",
                "updated_at",
            ]
        )
        return attempt

    @patch("apps.attempts.tasks.finalize_attempt_locked")
    def test_only_expired_attempts_are_finalized(self, finalize_mock):
        finalize_mock.side_effect = self.finalize_side_effect

        now = timezone.now()

        expired = self.create_attempt(
            self.assignments[0],
            now - timedelta(minutes=5),
        )

        active = self.create_attempt(
            self.assignments[1],
            now + timedelta(minutes=20),
        )

        result = finalize_expired_attempts.run(batch_size=200)

        expired.refresh_from_db()
        active.refresh_from_db()

        self.assertEqual(result["scanned"], 1)
        self.assertEqual(result["completed"], 1)
        self.assertEqual(result["skipped"], 0)
        self.assertEqual(result["failed"], 0)

        self.assertEqual(
            expired.status,
            Attempt.Status.SUBMITTED,
        )

        self.assertEqual(
            active.status,
            Attempt.Status.IN_PROGRESS,
        )

        finalize_mock.assert_called_once()

    @patch("apps.attempts.tasks.finalize_attempt_locked")
    def test_batch_size_limits_number_of_attempts(self, finalize_mock):
        finalize_mock.side_effect = self.finalize_side_effect

        now = timezone.now()

        first = self.create_attempt(
            self.assignments[0],
            now - timedelta(minutes=10),
        )

        second = self.create_attempt(
            self.assignments[1],
            now - timedelta(minutes=5),
        )

        result = finalize_expired_attempts.run(batch_size=1)

        first.refresh_from_db()
        second.refresh_from_db()

        self.assertEqual(result["scanned"], 1)
        self.assertEqual(result["completed"], 1)

        self.assertEqual(
            first.status,
            Attempt.Status.SUBMITTED,
        )

        self.assertEqual(
            second.status,
            Attempt.Status.IN_PROGRESS,
        )

        finalize_mock.assert_called_once()

    @patch("apps.attempts.tasks.finalize_attempt_locked")
    def test_repeated_task_does_not_finalize_attempt_twice(self, finalize_mock):
        finalize_mock.side_effect = self.finalize_side_effect

        attempt = self.create_attempt(
            self.assignments[0],
            timezone.now() - timedelta(minutes=5),
        )

        first_result = finalize_expired_attempts.run(batch_size=200)
        second_result = finalize_expired_attempts.run(batch_size=200)

        attempt.refresh_from_db()

        self.assertEqual(first_result["completed"], 1)
        self.assertEqual(second_result["scanned"], 0)
        self.assertEqual(second_result["completed"], 0)
        self.assertEqual(finalize_mock.call_count, 1)
        self.assertEqual(attempt.status, Attempt.Status.SUBMITTED)

    def test_invalid_batch_size_is_rejected(self):
        for value in (0, -1, True, "200"):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    finalize_expired_attempts.run(batch_size=value)
