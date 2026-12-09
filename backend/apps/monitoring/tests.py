from datetime import timedelta

from django.contrib.auth import get_user_model
from django.urls import reverse
from django.utils import timezone

from rest_framework.test import APITestCase
from rest_framework import status

from apps.answers.models import Answer
from apps.attempts.models import Attempt
from apps.exams.models import (
    Exam,
    ExamPublication,
    PublishedQuestion,
    ExamAssignment,
)


User = get_user_model()


class ExamMonitoringAPITests(APITestCase):

    def setUp(self):
        self.teacher = User.objects.create_user(
            username="teacher_one",
            password="test-password",
            role="teacher",
        )

        self.other_teacher = User.objects.create_user(
            username="teacher_two",
            password="test-password",
            role="teacher",
        )

        self.admin = User.objects.create_user(
            username="admin_one",
            password="test-password",
            role="admin",
        )

        self.student_one = User.objects.create_user(
            username="student_one",
            password="test-password",
            first_name="Alex",
            last_name="Smith",
            role="student",
        )

        self.student_two = User.objects.create_user(
            username="student_two",
            password="test-password",
            role="student",
        )

        now = timezone.now()

        self.exam = Exam.objects.create(
            owner=self.teacher,
            name="Monitoring test exam",
            status=Exam.Status.PUBLISHED,
        )

        self.publication = ExamPublication.objects.create(
            exam=self.exam,
            name="Monitoring test exam",
            instructions="Test instructions",
            opens_at=now - timedelta(minutes=10),
            closes_at=now + timedelta(hours=2),
            duration_minutes=60,
            pass_percent=50,
        )

        self.question_one = PublishedQuestion.objects.create(
            publication=self.publication,
            title="Question one",
            question_type="text",
            position=1,
            points=1,
        )

        self.question_two = PublishedQuestion.objects.create(
            publication=self.publication,
            title="Question two",
            question_type="text",
            position=2,
            points=1,
        )

        self.assignment_one = ExamAssignment.objects.create(
            publication=self.publication,
            student=self.student_one,
        )

        self.assignment_two = ExamAssignment.objects.create(
            publication=self.publication,
            student=self.student_two,
        )

        self.url = reverse(
            "exam-monitoring",
            kwargs={"exam_id": self.exam.id},
        )

    def create_attempt(self, assignment, answered_count=0):
        now = timezone.now()

        attempt = Attempt.objects.create(
            assignment=assignment,
            status=Attempt.Status.IN_PROGRESS,
            started_at=now,
            deadline_at=now + timedelta(minutes=60),
            event_version=3,
        )

        questions = [
            self.question_one,
            self.question_two,
        ]

        for question in questions[:answered_count]:
            Answer.objects.create(
                attempt=attempt,
                question=question,
                value="Test answer",
                revision=1,
            )

        return attempt

    def test_teacher_can_view_assigned_students(self):
        self.client.force_authenticate(user=self.teacher)

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(
            response.data["statistics"]["total_students"],
            2,
        )
        self.assertEqual(len(response.data["students"]), 2)

    def test_student_cannot_access_monitoring(self):
        self.client.force_authenticate(user=self.student_one)

        response = self.client.get(self.url)

        self.assertEqual(
            response.status_code,
            status.HTTP_403_FORBIDDEN,
        )

    def test_other_teacher_cannot_monitor_exam(self):
        self.client.force_authenticate(user=self.other_teacher)

        response = self.client.get(self.url)

        self.assertEqual(
            response.status_code,
            status.HTTP_403_FORBIDDEN,
        )

    def test_admin_can_monitor_exam(self):
        self.client.force_authenticate(user=self.admin)

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_monitoring_shows_attempt_progress(self):
        self.create_attempt(
            self.assignment_one,
            answered_count=1,
        )

        self.client.force_authenticate(user=self.teacher)

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)

        students = {
            item["username"]: item
            for item in response.data["students"]
        }

        first_student = students["student_one"]
        second_student = students["student_two"]

        self.assertEqual(first_student["status"], Attempt.Status.IN_PROGRESS)
        self.assertEqual(first_student["answered_questions"], 1)
        self.assertEqual(first_student["total_questions"], 2)
        self.assertEqual(first_student["progress_percent"], 50)

        self.assertEqual(second_student["status"], "not_started")
        self.assertEqual(second_student["answered_questions"], 0)

        self.assertEqual(
            response.data["statistics"]["in_progress"],
            1,
        )

        self.assertEqual(
            response.data["statistics"]["not_started"],
            1,
        )
    def test_monitoring_searches_students(self):
        self.client.force_authenticate(user=self.teacher)

        response = self.client.get(
            self.url,
            {"search": "Alex"},
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data["students"]), 1)
        self.assertEqual(
            response.data["students"][0]["username"],
            "student_one",
        )

    def test_monitoring_filters_by_status(self):
        self.create_attempt(self.assignment_one)

        self.client.force_authenticate(user=self.teacher)

        response = self.client.get(
            self.url,
            {"status": Attempt.Status.IN_PROGRESS},
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data["students"]), 1)
        self.assertEqual(
            response.data["students"][0]["username"],
            "student_one",
        )

    def test_monitoring_filters_not_started_students(self):
        self.create_attempt(self.assignment_one)

        self.client.force_authenticate(user=self.teacher)

        response = self.client.get(
            self.url,
            {"status": "not_started"},
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data["students"]), 1)
        self.assertEqual(
            response.data["students"][0]["username"],
            "student_two",
        )

    def test_monitoring_paginates_students(self):
        self.client.force_authenticate(user=self.teacher)

        response = self.client.get(
            self.url,
            {"page": 1, "page_size": 1},
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data["students"]), 1)
        self.assertEqual(response.data["pagination"]["count"], 2)
        self.assertEqual(response.data["pagination"]["total_pages"], 2)
        self.assertEqual(response.data["pagination"]["next_page"], 2)
        self.assertIsNone(
            response.data["pagination"]["previous_page"]
        )

    def test_monitoring_statistics_ignore_filters(self):
        self.create_attempt(self.assignment_one)

        self.client.force_authenticate(user=self.teacher)

        response = self.client.get(
            self.url,
            {
                "status": Attempt.Status.IN_PROGRESS,
                "page_size": 1,
            },
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(
            response.data["statistics"]["total_students"],
            2,
        )
        self.assertEqual(
            response.data["statistics"]["in_progress"],
            1,
        )
        self.assertEqual(
            response.data["statistics"]["not_started"],
            1,
        )

    def test_monitoring_rejects_invalid_status(self):
        self.client.force_authenticate(user=self.teacher)

        response = self.client.get(
            self.url,
            {"status": "unknown"},
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

    def test_monitoring_rejects_invalid_page_size(self):
        self.client.force_authenticate(user=self.teacher)

        response = self.client.get(
            self.url,
            {"page_size": 500},
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )
