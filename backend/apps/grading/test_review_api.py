from decimal import Decimal

from rest_framework.test import APITestCase

from apps.attempts.models import Attempt
from apps.attempts.services import save_answer, start_attempt, submit_attempt
from apps.attempts.testing import build_published_exam, make_user, new_key
from apps.audit.models import AuditLog
from apps.results.models import ExamResult

from .models import Grade


class ReviewFlowMixin:

    def setUp(self):
        self.teacher = make_user("rv_teacher", "teacher")
        self.other_teacher = make_user("rv_other_teacher", "teacher")
        self.admin = make_user("rv_admin", "admin")
        self.student = make_user("rv_student", "student")
        self.other_student = make_user("rv_other_student", "student")

        self.data = build_published_exam(
            self.teacher,
            [self.student, self.other_student],
        )

    def run_attempt(self, student, answers):
        attempt, _ = start_attempt(self.data.exam.id, student)

        for question, value in answers:
            save_answer(
                attempt_id=attempt.id,
                question_id=question.id,
                student=student,
                value=value,
                base_revision=0,
                idempotency_key=new_key(),
            )

        submit_attempt(attempt.id, student)
        attempt.refresh_from_db()
        return attempt

    def submit_with_text(self, text="Потому что 2 + 2 = 4"):
        return self.run_attempt(
            self.student,
            [
                (self.data.choice, str(self.data.correct.id)),
                (self.data.text, text),
            ],
        )

    def grade_url(self, attempt, question=None):
        question = question or self.data.text
        return f"/api/v1/attempts/{attempt.id}/grades/{question.id}/"

    def put_grade(self, attempt, score, base_revision, comment="", user=None):
        self.client.force_authenticate(user or self.teacher)
        return self.client.put(
            self.grade_url(attempt),
            {
                "score": score,
                "comment": comment,
                "base_revision": base_revision,
            },
            format="json",
        )

    def publish(self, attempt, user=None):
        self.client.force_authenticate(user or self.teacher)
        return self.client.post(
            f"/api/v1/attempts/{attempt.id}/result/publish/",
        )


class ReviewAPITests(ReviewFlowMixin, APITestCase):

    def test_text_answer_keeps_attempt_submitted(self):
        attempt = self.submit_with_text()
        self.assertEqual(attempt.status, Attempt.Status.SUBMITTED)

    def test_owner_sees_review_with_keys(self):
        attempt = self.submit_with_text()
        self.client.force_authenticate(self.teacher)

        response = self.client.get(f"/api/v1/attempts/{attempt.id}/review/")

        self.assertEqual(response.status_code, 200)
        choice = response.data["questions"][0]
        self.assertIn("is_correct", choice["options"][0])
        text = response.data["questions"][1]
        self.assertEqual(text["grade"]["status"], Grade.Status.PENDING)
        self.assertEqual(text["grade"]["revision"], 0)

    def test_admin_can_review(self):
        attempt = self.submit_with_text()
        self.client.force_authenticate(self.admin)

        response = self.client.get(f"/api/v1/attempts/{attempt.id}/review/")

        self.assertEqual(response.status_code, 200)

    def test_other_teacher_gets_404(self):
        attempt = self.submit_with_text()
        self.client.force_authenticate(self.other_teacher)

        response = self.client.get(f"/api/v1/attempts/{attempt.id}/review/")

        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.data["code"], "not_found")

    def test_student_owner_gets_403(self):
        attempt = self.submit_with_text()
        self.client.force_authenticate(self.student)

        response = self.client.get(f"/api/v1/attempts/{attempt.id}/review/")

        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.data["code"], "forbidden")

    def test_manual_grade_moves_attempt_to_graded(self):
        attempt = self.submit_with_text()
        version = attempt.event_version

        response = self.put_grade(attempt, 3, 0, "Указан основной принцип")

        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["revision"], 1)
        self.assertEqual(response.data["score"], 3)
        self.assertEqual(response.data["attempt_status"], Attempt.Status.GRADED)

        attempt.refresh_from_db()
        self.assertEqual(attempt.status, Attempt.Status.GRADED)
        self.assertEqual(attempt.event_version, version + 1)
        self.assertTrue(
            AuditLog.objects.filter(action="grade.updated").exists()
        )

    def test_stale_revision_returns_grade_conflict(self):
        attempt = self.submit_with_text()
        self.put_grade(attempt, 3, 0)

        response = self.put_grade(attempt, 1, 0, user=self.admin)

        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.data["code"], "grade_conflict")
        self.assertEqual(response.data["meta"]["current_revision"], 1)
        self.assertEqual(response.data["meta"]["score"], 3)

    def test_regrade_with_current_revision_does_not_bump_event_version(self):
        attempt = self.submit_with_text()
        self.put_grade(attempt, 3, 0)
        attempt.refresh_from_db()
        version = attempt.event_version

        response = self.put_grade(attempt, 4, 1)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["revision"], 2)
        attempt.refresh_from_db()
        self.assertEqual(attempt.event_version, version)

    def test_invalid_scores_are_rejected(self):
        attempt = self.submit_with_text()

        for score in (4.5, 6, -1, "3", True):
            response = self.put_grade(attempt, score, 0)
            self.assertEqual(response.status_code, 400, score)
            self.assertEqual(response.data["code"], "invalid_grade")

        response = self.put_grade(attempt, 3, 0, comment="x" * 2001)
        self.assertEqual(response.data["code"], "invalid_grade")

    def test_closed_question_cannot_be_graded_manually(self):
        attempt = self.submit_with_text()
        self.client.force_authenticate(self.teacher)

        response = self.client.put(
            self.grade_url(attempt, self.data.choice),
            {"score": 1, "base_revision": 0},
            format="json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data["code"], "invalid_grade")

    def test_publish_before_grading_is_rejected(self):
        attempt = self.submit_with_text()

        response = self.publish(attempt)

        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.data["code"], "grading_incomplete")

    def test_publish_is_idempotent(self):
        attempt = self.submit_with_text()
        self.put_grade(attempt, 0, 0)

        first = self.publish(attempt)
        second = self.publish(attempt, user=self.admin)

        self.assertEqual(first.status_code, 200)
        self.assertEqual(second.status_code, 200)
        self.assertEqual(first.data["released_at"], second.data["released_at"])
        self.assertEqual(ExamResult.objects.filter(attempt=attempt).count(), 1)

        attempt.refresh_from_db()
        self.assertEqual(attempt.status, Attempt.Status.PUBLISHED)

    def test_zero_score_counts_as_graded(self):
        attempt = self.submit_with_text()

        self.put_grade(attempt, 0, 0)
        response = self.publish(attempt)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(Decimal(response.data["score"]), Decimal("5"))

    def test_grade_after_publish_is_rejected(self):
        attempt = self.submit_with_text()
        self.put_grade(attempt, 2, 0)
        self.publish(attempt)

        response = self.put_grade(attempt, 5, 1)

        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.data["code"], "result_already_published")


class StudentResultAPITests(ReviewFlowMixin, APITestCase):

    def result_url(self, attempt):
        return f"/api/v1/attempts/{attempt.id}/result/"

    def test_result_hidden_before_publication(self):
        attempt = self.submit_with_text()
        self.client.force_authenticate(self.student)

        response = self.client.get(self.result_url(attempt))

        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.data["code"], "result_not_published")
        self.assertNotIn("score", response.data)

    def test_published_result_has_breakdown_without_keys(self):
        attempt = self.submit_with_text()
        self.put_grade(attempt, 4, 0, "Хорошо")
        self.publish(attempt)
        self.client.force_authenticate(self.student)

        response = self.client.get(self.result_url(attempt))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(Decimal(response.data["score"]), Decimal("9"))
        self.assertEqual(Decimal(response.data["max_score"]), Decimal("10"))

        text = response.data["questions"][1]
        self.assertEqual(text["comment"], "Хорошо")
        self.assertEqual(text["answer"], "Потому что 2 + 2 = 4")

        for question in response.data["questions"]:
            self.assertNotIn("grade", question)
            for option in question["options"]:
                self.assertNotIn("is_correct", option)

    def test_other_student_gets_404(self):
        attempt = self.submit_with_text()
        self.put_grade(attempt, 4, 0)
        self.publish(attempt)
        self.client.force_authenticate(self.other_student)

        response = self.client.get(self.result_url(attempt))

        self.assertEqual(response.status_code, 404)


class ScoringRulesTests(ReviewFlowMixin, APITestCase):

    def setUp(self):
        self.teacher = make_user("sc_teacher", "teacher")
        self.student = make_user("sc_student", "student")

    def test_two_of_three_at_67_percent_is_not_passed(self):
        self.data = build_published_exam(
            self.teacher,
            [self.student],
            pass_percent=67,
            choice_points=2,
            text_points=1,
        )
        attempt = self.submit_with_text()

        self.put_grade(attempt, 0, 0)
        self.publish(attempt)

        result = ExamResult.objects.get(attempt=attempt)
        self.assertEqual(result.earned_points, Decimal("2"))
        self.assertEqual(result.total_points, Decimal("3"))
        self.assertEqual(result.percentage, Decimal("66.67"))
        self.assertFalse(result.is_passed)

    def test_partial_multiple_choice_and_blank_text_give_zero(self):
        self.data = build_published_exam(
            self.teacher,
            [self.student],
            with_multiple=True,
        )
        options = self.data.multiple_options

        attempt = self.run_attempt(
            self.student,
            [
                (self.data.choice, str(self.data.correct.id)),
                (self.data.multiple, [str(options[0].id)]),
                (self.data.text, "   "),
            ],
        )

        self.assertEqual(attempt.status, Attempt.Status.GRADED)

        result = ExamResult.objects.get(attempt=attempt)
        self.assertEqual(result.earned_points, Decimal("5"))
        self.assertEqual(result.status, ExamResult.Status.READY)

        response = self.publish(attempt)
        self.assertEqual(response.status_code, 200)
