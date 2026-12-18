import threading
from datetime import timedelta
from decimal import Decimal

from django.db import connection
from django.test import TransactionTestCase
from django.utils import timezone

from apps.answers.models import Answer
from apps.audit.models import AuditLog
from apps.exams.models import (
    Exam,
    ExamAssignment,
    ExamGroup,
    ExamPublication,
    ExamQuestion,
    PublishedQuestion,
)
from apps.exams.services.publication import publish_exam
from apps.grading.models import Grade
from apps.grading.services import GradingError, grade_answer, publish_attempt_result
from apps.groups.models import StudyGroup
from apps.questions.models import Question, QuestionOption
from apps.results.models import ExamResult

from .models import Attempt
from .services import AttemptFlowError, save_answer, start_attempt, submit_attempt
from .tasks import finalize_expired_attempts
from .testing import build_published_exam, make_user, new_key


def run_parallel(*functions):
    barrier = threading.Barrier(len(functions))
    results = [None] * len(functions)

    def worker(index, function):
        try:
            barrier.wait()
            results[index] = ("ok", function())
        except Exception as error:
            results[index] = ("error", error)
        finally:
            connection.close()

    threads = [
        threading.Thread(target=worker, args=(index, function))
        for index, function in enumerate(functions)
    ]

    for thread in threads:
        thread.start()

    for thread in threads:
        thread.join(timeout=30)

    return results


class ConcurrencyTests(TransactionTestCase):

    def setUp(self):
        self.teacher = make_user("cc_teacher", "teacher")
        self.student = make_user("cc_student", "student")

    def test_parallel_start_creates_one_attempt(self):
        data = build_published_exam(self.teacher, [self.student])

        results = run_parallel(
            lambda: start_attempt(data.exam.id, self.student)[0].id,
            lambda: start_attempt(data.exam.id, self.student)[0].id,
        )

        self.assertEqual([status for status, _ in results], ["ok", "ok"])
        self.assertEqual(results[0][1], results[1][1])
        self.assertEqual(Attempt.objects.count(), 1)

    def test_parallel_publish_creates_one_snapshot(self):
        shared = make_user("cc_shared", "student")
        first_group = StudyGroup.objects.create(name="A", teacher=self.teacher)
        second_group = StudyGroup.objects.create(name="B", teacher=self.teacher)
        first_group.students.add(self.student, shared)
        second_group.students.add(shared)

        question = Question.objects.create(
            teacher=self.teacher,
            title="2 + 2?",
            question_type="single_choice",
        )
        QuestionOption.objects.create(question=question, text="4", is_correct=True, order=1)
        QuestionOption.objects.create(question=question, text="5", is_correct=False, order=2)

        now = timezone.now()
        exam = Exam.objects.create(
            owner=self.teacher,
            name="Параллельная публикация",
            opens_at=now + timedelta(hours=1),
            closes_at=now + timedelta(hours=3),
            duration_minutes=30,
            pass_percent=50,
        )
        ExamGroup.objects.create(exam=exam, group=first_group)
        ExamGroup.objects.create(exam=exam, group=second_group)
        ExamQuestion.objects.create(exam=exam, question=question, position=1, points=2)

        results = run_parallel(
            lambda: publish_exam(exam.id, self.teacher).id,
            lambda: publish_exam(exam.id, self.teacher).id,
        )

        self.assertEqual([status for status, _ in results], ["ok", "ok"])
        self.assertEqual(results[0][1], results[1][1])
        self.assertEqual(ExamPublication.objects.filter(exam=exam).count(), 1)
        self.assertEqual(PublishedQuestion.objects.count(), 1)
        self.assertEqual(ExamAssignment.objects.count(), 2)
        self.assertEqual(
            ExamAssignment.objects.filter(student=shared).count(),
            1,
        )

    def test_save_and_submit_are_serialized(self):
        data = build_published_exam(self.teacher, [self.student], with_text=False)
        attempt, _ = start_attempt(data.exam.id, self.student)

        results = run_parallel(
            lambda: save_answer(
                attempt.id,
                data.choice.id,
                self.student,
                str(data.correct.id),
                0,
                new_key(),
            ),
            lambda: submit_attempt(attempt.id, self.student),
        )

        attempt.refresh_from_db()
        save_status, save_result = results[0]

        self.assertEqual(results[1][0], "ok")
        self.assertIn(attempt.status, (Attempt.Status.GRADED,))

        result = ExamResult.objects.get(attempt=attempt)

        if save_status == "ok":
            self.assertEqual(result.earned_points, Decimal("5"))
            self.assertTrue(
                Answer.objects.filter(
                    attempt=attempt,
                    updated_at__lte=attempt.finalized_at,
                ).exists()
            )
        else:
            self.assertIsInstance(save_result, AttemptFlowError)
            self.assertEqual(save_result.code, "attempt_closed")
            self.assertFalse(Answer.objects.filter(attempt=attempt).exists())
            self.assertEqual(result.earned_points, Decimal("0"))

    def test_manual_submit_and_two_workers_finalize_once(self):
        data = build_published_exam(self.teacher, [self.student], with_text=False)
        attempt, _ = start_attempt(data.exam.id, self.student)
        save_answer(
            attempt.id,
            data.choice.id,
            self.student,
            str(data.correct.id),
            0,
            new_key(),
        )
        Attempt.objects.filter(pk=attempt.id).update(
            started_at=timezone.now() - timedelta(minutes=10),
            deadline_at=timezone.now() - timedelta(seconds=1),
        )

        results = run_parallel(
            lambda: submit_attempt(attempt.id, self.student),
            lambda: finalize_expired_attempts(batch_size=10),
            lambda: finalize_expired_attempts(batch_size=10),
        )

        self.assertEqual([status for status, _ in results], ["ok", "ok", "ok"])

        attempt.refresh_from_db()
        self.assertEqual(attempt.finish_reason, Attempt.FinishReason.TIMEOUT)
        self.assertEqual(attempt.finished_at, attempt.deadline_at)
        self.assertEqual(
            AuditLog.objects.filter(
                action__in=["attempt.timeout", "attempt.finished"],
                object_id=str(attempt.id),
            ).count(),
            1,
        )
        self.assertEqual(Grade.objects.filter(answer__attempt=attempt).count(), 1)
        self.assertEqual(ExamResult.objects.filter(attempt=attempt).count(), 1)

    def test_grade_change_and_publish_are_serialized(self):
        data = build_published_exam(self.teacher, [self.student])
        attempt, _ = start_attempt(data.exam.id, self.student)
        save_answer(attempt.id, data.text.id, self.student, "Ответ", 0, new_key())
        submit_attempt(attempt.id, self.student)
        grade_answer(attempt.id, data.text.id, self.teacher, 1, "", 0)

        results = run_parallel(
            lambda: grade_answer(attempt.id, data.text.id, self.teacher, 5, "", 1),
            lambda: publish_attempt_result(attempt.id, self.teacher),
        )

        self.assertEqual(results[1][0], "ok")

        result = ExamResult.objects.get(attempt=attempt)
        grade = Grade.objects.get(answer__attempt=attempt)

        self.assertEqual(result.status, ExamResult.Status.RELEASED)
        self.assertEqual(result.earned_points, grade.points_awarded)

        if results[0][0] == "ok":
            self.assertEqual(grade.points_awarded, Decimal("5"))
        else:
            self.assertIsInstance(results[0][1], GradingError)
            self.assertEqual(results[0][1].code, "result_already_published")
            self.assertEqual(grade.points_awarded, Decimal("1"))
