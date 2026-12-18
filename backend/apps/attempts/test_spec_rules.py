from datetime import timedelta
from unittest.mock import patch

from django.core.cache.backends.locmem import LocMemCache
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APITestCase
from rest_framework.throttling import ScopedRateThrottle

from apps.answers.models import Answer, IdempotencyRecord
from apps.answers.tasks import cleanup_idempotency_records

from .models import Attempt
from .services import (
    AttemptFlowError,
    finalize_attempt_locked,
    save_answer,
    start_attempt,
    submit_attempt,
)
from .testing import build_published_exam, make_user, new_key


class DeadlineRulesTests(TestCase):

    def setUp(self):
        self.teacher = make_user("dl_teacher", "teacher")
        self.student = make_user("dl_student", "student")
        self.data = build_published_exam(self.teacher, [self.student])
        self.attempt, _ = start_attempt(self.data.exam.id, self.student)

    def save(self, value, base_revision, key):
        return save_answer(
            self.attempt.id,
            self.data.choice.id,
            self.student,
            value,
            base_revision,
            key,
        )

    def expire(self):
        Attempt.objects.filter(pk=self.attempt.id).update(
            deadline_at=timezone.now() - timedelta(seconds=1),
            started_at=timezone.now() - timedelta(minutes=5),
        )

    def test_write_after_timeout_returns_deadline_passed(self):
        self.expire()
        attempt = Attempt.objects.get(pk=self.attempt.id)
        finalize_attempt_locked(attempt)

        with self.assertRaises(AttemptFlowError) as error:
            self.save(str(self.data.correct.id), 0, new_key())

        self.assertEqual(error.exception.code, "deadline_passed")

    def test_write_after_manual_submit_returns_attempt_closed(self):
        submit_attempt(self.attempt.id, self.student)

        with self.assertRaises(AttemptFlowError) as error:
            self.save(str(self.data.correct.id), 0, new_key())

        self.assertEqual(error.exception.code, "attempt_closed")

    def test_retry_after_deadline_confirms_old_write(self):
        key = new_key()
        first, _ = self.save(str(self.data.correct.id), 0, key)

        self.expire()

        repeat, status = self.save(str(self.data.correct.id), 0, key)
        self.assertEqual(status, 200)
        self.assertEqual(repeat, first)

        response, status = self.save(str(self.data.wrong.id), 1, new_key())
        self.assertEqual(status, 409)
        self.assertEqual(response["code"], "deadline_passed")

        answer = Answer.objects.get(attempt=self.attempt)
        self.assertEqual(answer.value, str(self.data.correct.id))

    def test_clear_then_old_retry_does_not_restore_value(self):
        key = new_key()
        self.save(str(self.data.correct.id), 0, key)
        cleared, _ = self.save(None, 1, new_key())

        self.assertEqual(cleared["answered_count"], 0)

        self.save(str(self.data.correct.id), 0, key)

        answer = Answer.objects.get(attempt=self.attempt)
        self.assertIsNone(answer.value)
        self.assertEqual(answer.revision, 2)


class AuthAndErrorFormatTests(APITestCase):

    def setUp(self):
        self.user = make_user("auth_student", "student")

    def login(self):
        return self.client.post(
            "/api/v1/auth/login/",
            {"username": "auth_student", "password": "test-password"},
            format="json",
        )

    def test_login_returns_tokens_and_user(self):
        response = self.login()

        self.assertEqual(response.status_code, 200)
        self.assertIn("access", response.data)
        self.assertEqual(response.data["user"]["role"], "student")

    def test_logout_blacklists_refresh_token(self):
        tokens = self.login().data
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {tokens['access']}")

        logout = self.client.post(
            "/api/v1/auth/logout/",
            {"refresh": tokens["refresh"]},
            format="json",
        )
        refresh = self.client.post(
            "/api/v1/auth/token/refresh/",
            {"refresh": tokens["refresh"]},
            format="json",
        )

        self.assertEqual(logout.status_code, 205)
        self.assertEqual(refresh.status_code, 401)

    def test_anonymous_request_uses_application_error_format(self):
        response = self.client.get("/api/v1/auth/me/")

        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.data["code"], "authentication_required")
        self.assertIn("meta", response.data)

    def test_response_has_request_id(self):
        response = self.client.get("/api/v1/auth/me/")

        self.assertIn("X-Request-ID", response)

    def test_login_is_rate_limited(self):
        cache = LocMemCache("throttle-test", {})

        with patch.object(ScopedRateThrottle, "cache", cache), patch.object(
            ScopedRateThrottle,
            "THROTTLE_RATES",
            {"login": "2/min", "answer_save": "100/min"},
        ):
            self.login()
            self.login()
            response = self.login()

        self.assertEqual(response.status_code, 429)
        self.assertEqual(response.data["code"], "rate_limited")
        self.assertIn("Retry-After", response)


class IdempotencyCleanupTests(TestCase):

    def test_old_records_are_removed(self):
        student = make_user("ic_student", "student")
        old = IdempotencyRecord.objects.create(
            user=student,
            operation="save_answer",
            resource_id="a:b",
            key=new_key(),
            request_hash="x",
            response_data={},
        )
        fresh = IdempotencyRecord.objects.create(
            user=student,
            operation="save_answer",
            resource_id="a:c",
            key=new_key(),
            request_hash="y",
            response_data={},
        )
        IdempotencyRecord.objects.filter(pk=old.pk).update(
            created_at=timezone.now() - timedelta(hours=72),
        )

        result = cleanup_idempotency_records()

        self.assertEqual(result["deleted"], 1)
        self.assertTrue(IdempotencyRecord.objects.filter(pk=fresh.pk).exists())
