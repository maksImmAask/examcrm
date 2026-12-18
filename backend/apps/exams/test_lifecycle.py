from datetime import timedelta
from unittest.mock import patch

from django.utils import timezone
from rest_framework.test import APITestCase

from apps.attempts.models import Attempt
from apps.attempts.services import save_answer, start_attempt, submit_attempt
from apps.attempts.testing import build_published_exam, make_user, new_key
from apps.grading.services import publish_attempt_result
from apps.groups.models import StudyGroup
from apps.questions.models import Question

from .models import Exam


class ExamLockAndConfigurationTests(APITestCase):

    def setUp(self):
        self.teacher = make_user("lc_teacher", "teacher")
        self.student = make_user("lc_student", "student")
        self.client.force_authenticate(self.teacher)

    def test_published_exam_cannot_be_edited_or_deleted(self):
        data = build_published_exam(self.teacher, [self.student])
        url = f"/api/v1/exams/{data.exam.id}/"

        patch_response = self.client.patch(url, {"name": "Новое"}, format="json")
        delete_response = self.client.delete(url)

        self.assertEqual(patch_response.status_code, 409)
        self.assertEqual(patch_response.data["code"], "exam_locked")
        self.assertEqual(delete_response.status_code, 409)
        self.assertTrue(Exam.objects.filter(pk=data.exam.id).exists())

    def test_configuration_replaces_groups_and_questions(self):
        group = StudyGroup.objects.create(name="Группа", teacher=self.teacher)
        group.students.add(self.student)
        first = Question.objects.create(
            teacher=self.teacher,
            title="Вопрос 1",
            question_type="text",
        )
        second = Question.objects.create(
            teacher=self.teacher,
            title="Вопрос 2",
            question_type="text",
        )
        exam = Exam.objects.create(owner=self.teacher, name="Черновик")

        response = self.client.put(
            f"/api/v1/exams/{exam.id}/configuration/",
            {
                "groups": [group.id],
                "questions": [
                    {"question": second.id, "position": 1, "points": 3},
                    {"question": first.id, "position": 2, "points": 7},
                ],
            },
            format="json",
        )

        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["total_questions"], 2)
        self.assertEqual(response.data["total_points"], 10)
        self.assertEqual(response.data["questions"][0]["question"], second.id)

    def test_configuration_of_published_exam_is_locked(self):
        data = build_published_exam(self.teacher, [self.student])

        response = self.client.put(
            f"/api/v1/exams/{data.exam.id}/configuration/",
            {"groups": [], "questions": []},
            format="json",
        )

        self.assertEqual(response.status_code, 409)


class ExamArchiveTests(APITestCase):

    def setUp(self):
        self.teacher = make_user("ar_teacher", "teacher")
        self.student = make_user("ar_student", "student")
        self.data = build_published_exam(
            self.teacher,
            [self.student],
            with_text=False,
        )
        self.url = f"/api/v1/exams/{self.data.exam.id}/archive/"
        self.client.force_authenticate(self.teacher)

    def close_window(self):
        past = timezone.now() - timedelta(seconds=1)
        self.data.publication.closes_at = past
        self.data.publication.save(update_fields=["closes_at"])

    def finish_attempt(self):
        attempt, _ = start_attempt(self.data.exam.id, self.student)
        save_answer(
            attempt.id,
            self.data.choice.id,
            self.student,
            str(self.data.correct.id),
            0,
            new_key(),
        )
        submit_attempt(attempt.id, self.student)
        return attempt

    def test_cannot_archive_open_exam(self):
        response = self.client.post(self.url)

        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.data["code"], "exam_locked")

    def test_cannot_archive_with_unpublished_results(self):
        self.finish_attempt()
        self.close_window()

        response = self.client.post(self.url)

        self.assertEqual(response.status_code, 409)

    def test_archive_after_all_results_published(self):
        attempt = self.finish_attempt()
        publish_attempt_result(attempt.id, self.teacher)
        self.close_window()

        response = self.client.post(self.url)
        repeat = self.client.post(self.url)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["status"], Exam.Status.ARCHIVED)
        self.assertEqual(repeat.status_code, 200)

        self.client.force_authenticate(self.student)
        exams = self.client.get("/api/v1/me/exams/")
        results = self.client.get(f"/api/v1/attempts/{attempt.id}/result/")

        self.assertEqual(exams.data, [])
        self.assertEqual(results.status_code, 200)


class StudentExamEndpointsTests(APITestCase):

    def setUp(self):
        self.teacher = make_user("me_teacher", "teacher")
        self.student = make_user("me_student", "student")
        self.other = make_user("me_other", "student")
        self.data = build_published_exam(self.teacher, [self.student])

    def test_me_exams_returns_stage_and_server_time(self):
        self.client.force_authenticate(self.student)

        response = self.client.get("/api/v1/me/exams/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data[0]["stage"], "open")
        self.assertIn("server_now", response.data[0])

    def test_me_exam_detail_for_unassigned_student_is_404(self):
        self.client.force_authenticate(self.other)

        response = self.client.get(f"/api/v1/me/exams/{self.data.exam.id}/")

        self.assertEqual(response.status_code, 404)

    def test_me_exam_detail(self):
        self.client.force_authenticate(self.student)

        response = self.client.get(f"/api/v1/me/exams/{self.data.exam.id}/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["exam_id"], str(self.data.exam.id))


class MonitorEndpointTests(APITestCase):

    def setUp(self):
        self.teacher = make_user("mn_teacher", "teacher")
        self.first = make_user("mn_first", "student")
        self.second = make_user("mn_second", "student")
        self.data = build_published_exam(
            self.teacher,
            [self.first, self.second],
            with_text=False,
        )
        self.client.force_authenticate(self.teacher)

    def test_draft_exam_monitor_returns_409(self):
        draft = Exam.objects.create(owner=self.teacher, name="Черновик")

        response = self.client.get(f"/api/v1/exams/{draft.id}/monitor/")

        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.data["code"], "exam_not_published")

    @patch("apps.monitoring.views.get_online_student_ids")
    def test_presence_filter_and_new_statuses(self, online_ids):
        online_ids.side_effect = lambda exam_id, ids: {
            item for item in ids if item == self.first.id
        }

        attempt, _ = start_attempt(self.data.exam.id, self.first)
        submit_attempt(attempt.id, self.first)

        url = f"/api/v1/exams/{self.data.exam.id}/monitor/"
        online = self.client.get(url, {"presence": "online"})
        offline = self.client.get(url, {"presence": "offline"})

        self.assertEqual(online.status_code, 200)
        self.assertEqual(len(online.data["students"]), 1)
        self.assertEqual(online.data["students"][0]["status"], Attempt.Status.GRADED)
        self.assertEqual(online.data["students"][0]["attempt_id"], str(attempt.id))
        self.assertEqual(online.data["statistics"]["graded"], 1)
        self.assertEqual(offline.data["students"][0]["status"], "not_started")
