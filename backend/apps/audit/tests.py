
from django.test import TestCase
from rest_framework.test import APIClient
from django.test import RequestFactory
from apps.users.models import User
from django.test import RequestFactory
from .models import AuditLog
from .services import log_action


class AuditLogServiceTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user(
            username="audit_admin",
            password="test-password",
            role=User.Role.ADMIN,
        )

        self.student = User.objects.create_user(
            username="audit_student",
            password="test-password",
            role=User.Role.STUDENT,
        )

    def test_log_action_creates_entry(self):
        entry = log_action(
            action="user.test",
            instance=self.student,
            user=self.admin,
            new_data={"role": "student"},
        )

        self.assertEqual(entry.user, self.admin)
        self.assertEqual(entry.action, "user.test")
        self.assertEqual(entry.model_name, "users.User")
        self.assertEqual(entry.object_id, str(self.student.pk))
        self.assertEqual(entry.new_data, {"role": "student"})

    def test_log_action_uses_request_user_and_ip(self):
        factory = RequestFactory()

        request = factory.post(
            "/",
            data={},
            REMOTE_ADDR="127.0.0.1",
            HTTP_USER_AGENT="Audit test",
        )
        request.user = self.admin

        entry = log_action(
            action="user.test",
            instance=self.student,
            request=request,
        )

        self.assertEqual(entry.user, self.admin)
        self.assertEqual(entry.ip_address, "127.0.0.1")
        self.assertEqual(entry.user_agent, "Audit test")

    def test_existing_log_cannot_be_modified(self):
        entry = log_action(
            action="user.test",
            instance=self.student,
            user=self.admin,
        )

        entry.action = "user.changed"

        with self.assertRaises(ValueError):
            entry.save()

    def test_log_cannot_be_deleted(self):
        entry = log_action(
            action="user.test",
            instance=self.student,
            user=self.admin,
        )

        with self.assertRaises(ValueError):
            entry.delete()

        self.assertTrue(
            AuditLog.objects.filter(pk=entry.pk).exists()
        )


class AuditLogAPITests(TestCase):
    def setUp(self):
        self.client = APIClient()

        self.admin = User.objects.create_user(
            username="audit_api_admin",
            password="test-password",
            role=User.Role.ADMIN,
        )

        self.student = User.objects.create_user(
            username="audit_api_student",
            password="test-password",
            role=User.Role.STUDENT,
        )

        self.entry = AuditLog.objects.create(
            user=self.student,
            action="exam.published",
            model_name="exams.Exam",
            object_id="exam-123",
            new_data={"status": "published"},
        )

    def test_admin_can_list_audit_logs(self):
        self.client.force_authenticate(self.admin)

        response = self.client.get("/api/v1/audit-logs/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 1)
        self.assertEqual(
            response.data["results"][0]["action"],
            "exam.published",
        )

    def test_student_cannot_list_audit_logs(self):
        self.client.force_authenticate(self.student)

        response = self.client.get("/api/v1/audit-logs/")

        self.assertEqual(response.status_code, 403)

    def test_anonymous_user_cannot_list_audit_logs(self):
        response = self.client.get("/api/v1/audit-logs/")

        self.assertEqual(response.status_code, 401)

    def test_admin_can_filter_audit_logs(self):
        self.client.force_authenticate(self.admin)

        response = self.client.get(
            "/api/v1/audit-logs/?action=exam.published&model=exams.Exam"
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 1)

    def test_audit_api_does_not_allow_creation(self):
        self.client.force_authenticate(self.admin)

        response = self.client.post(
            "/api/v1/audit-logs/",
            {
                "action": "fake.action",
                "model_name": "exams.Exam",
                "object_id": "123",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 405)

    def test_audit_api_does_not_allow_deletion(self):
        self.client.force_authenticate(self.admin)

        response = self.client.delete(
            f"/api/v1/audit-logs/{self.entry.pk}/"
        )

        self.assertEqual(response.status_code, 405)

    def test_audit_api_does_not_allow_updates(self):
        self.client.force_authenticate(self.admin)

        response = self.client.patch(
            f"/api/v1/audit-logs/{self.entry.pk}/",
            {"action": "fake.action"},
            format="json",
        )

        self.assertEqual(response.status_code, 405)
