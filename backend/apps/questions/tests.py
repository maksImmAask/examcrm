from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from apps.users.models import User
from apps.questions.models import Question, QuestionOption


class QuestionAPITests(APITestCase):

    def setUp(self):
        self.teacher = User.objects.create_user(
            username="teacher1",
            password="TestPassword123!",
            role=User.Role.TEACHER,
        )

        self.other_teacher = User.objects.create_user(
            username="teacher2",
            password="TestPassword123!",
            role=User.Role.TEACHER,
        )

        self.admin = User.objects.create_user(
            username="admin1",
            password="TestPassword123!",
            role=User.Role.ADMIN,
        )

        self.student = User.objects.create_user(
            username="student1",
            password="TestPassword123!",
            role=User.Role.STUDENT,
        )

        self.list_url = reverse("question-list")

        self.question = Question.objects.create(
            teacher=self.teacher,
            title="Первый вопрос",
            question_type=Question.QuestionType.SINGLE_CHOICE,
            points=2,
        )

        QuestionOption.objects.create(
            question=self.question,
            text="Правильный ответ",
            is_correct=True,
            order=0,
        )

        QuestionOption.objects.create(
            question=self.question,
            text="Неправильный ответ",
            is_correct=False,
            order=1,
        )

    def get_detail_url(self, question):
        return reverse(
            "question-detail",
            kwargs={"pk": question.pk},
        )

    def get_archive_url(self, question):
        return reverse(
            "question-archive",
            kwargs={"pk": question.pk},
        )

    def get_restore_url(self, question):
        return reverse(
            "question-restore",
            kwargs={"pk": question.pk},
        )

    def valid_question_data(self):
        return {
            "title": "Новый тестовый вопрос",
            "question_type": "single_choice",
            "points": 3,
            "explanation": "Объяснение ответа",
            "options": [
                {
                    "text": "Вариант A",
                    "is_correct": True,
                    "order": 0,
                },
                {
                    "text": "Вариант B",
                    "is_correct": False,
                    "order": 1,
                },
            ],
        }

    def get_results(self, response):
        if isinstance(response.data, dict):
            return response.data.get("results", [])

        return response.data

    def test_teacher_can_create_question(self):
        self.client.force_authenticate(self.teacher)

        response = self.client.post(
            self.list_url,
            self.valid_question_data(),
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(
            Question.objects.filter(teacher=self.teacher).count(),
            2,
        )

    def test_created_question_has_options(self):
        self.client.force_authenticate(self.teacher)

        response = self.client.post(
            self.list_url,
            self.valid_question_data(),
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

        question = Question.objects.get(
            title="Новый тестовый вопрос",
        )

        self.assertEqual(question.options.count(), 2)
        self.assertEqual(
            question.options.filter(is_correct=True).count(),
            1,
        )

    def test_teacher_sees_only_own_questions(self):
        self.client.force_authenticate(self.teacher)

        Question.objects.create(
            teacher=self.other_teacher,
            title="Чужой вопрос",
            question_type=Question.QuestionType.TEXT,
            points=1,
        )

        response = self.client.get(self.list_url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)

        results = self.get_results(response)

        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]["title"], "Первый вопрос")

    def test_teacher_cannot_open_other_teacher_question(self):
        self.client.force_authenticate(self.other_teacher)

        response = self.client.get(
            self.get_detail_url(self.question),
        )

        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_admin_can_view_all_questions(self):
        self.client.force_authenticate(self.admin)

        Question.objects.create(
            teacher=self.other_teacher,
            title="Вопрос другого преподавателя",
            question_type=Question.QuestionType.TEXT,
            points=1,
        )

        response = self.client.get(self.list_url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(self.get_results(response)), 2)

    def test_admin_cannot_create_question(self):
        self.client.force_authenticate(self.admin)

        response = self.client.post(
            self.list_url,
            self.valid_question_data(),
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_403_FORBIDDEN,
        )

    def test_student_cannot_view_questions(self):
        self.client.force_authenticate(self.student)

        response = self.client.get(self.list_url)

        self.assertEqual(
            response.status_code,
            status.HTTP_403_FORBIDDEN,
        )

    def test_anonymous_user_cannot_view_questions(self):
        response = self.client.get(self.list_url)

        self.assertEqual(
            response.status_code,
            status.HTTP_401_UNAUTHORIZED,
        )

    def test_teacher_can_update_own_question(self):
        self.client.force_authenticate(self.teacher)

        response = self.client.patch(
            self.get_detail_url(self.question),
            {"title": "Изменённый вопрос"},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)

        self.question.refresh_from_db()

        self.assertEqual(
            self.question.title,
            "Изменённый вопрос",
        )

    def test_teacher_can_replace_options(self):
        self.client.force_authenticate(self.teacher)

        response = self.client.patch(
            self.get_detail_url(self.question),
            {
                "options": [
                    {
                        "text": "Новый правильный ответ",
                        "is_correct": True,
                        "order": 0,
                    },
                    {
                        "text": "Новый неправильный ответ",
                        "is_correct": False,
                        "order": 1,
                    },
                ]
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)

        self.question.refresh_from_db()

        self.assertEqual(self.question.options.count(), 2)

        self.assertTrue(
            self.question.options.filter(
                text="Новый правильный ответ",
                is_correct=True,
            ).exists()
        )

    def test_teacher_can_archive_question(self):
        self.client.force_authenticate(self.teacher)

        response = self.client.post(
            self.get_archive_url(self.question),
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)

        self.question.refresh_from_db()

        self.assertFalse(self.question.is_active)

    def test_teacher_can_restore_question(self):
        self.client.force_authenticate(self.teacher)

        self.question.is_active = False
        self.question.save()

        response = self.client.post(
            self.get_restore_url(self.question),
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)

        self.question.refresh_from_db()

        self.assertTrue(self.question.is_active)

    def test_teacher_cannot_archive_other_teacher_question(self):
        self.client.force_authenticate(self.other_teacher)

        response = self.client.post(
            self.get_archive_url(self.question),
        )

        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_question_search_by_title(self):
        self.client.force_authenticate(self.teacher)

        response = self.client.get(
            self.list_url,
            {"search": "Первый вопрос"},
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(self.get_results(response)), 1)

    def test_question_filter_by_type(self):
        self.client.force_authenticate(self.teacher)

        Question.objects.create(
            teacher=self.teacher,
            title="Текстовый вопрос",
            question_type=Question.QuestionType.TEXT,
            points=1,
        )

        response = self.client.get(
            self.list_url,
            {"question_type": "text"},
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(self.get_results(response)), 1)
        self.assertEqual(
            self.get_results(response)[0]["question_type"],
            "text",
        )

    def test_question_filter_by_active_status(self):
        self.client.force_authenticate(self.teacher)

        self.question.is_active = False
        self.question.save()

        response = self.client.get(
            self.list_url,
            {"is_active": "false"},
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(self.get_results(response)), 1)

    def test_invalid_active_filter_returns_error(self):
        self.client.force_authenticate(self.teacher)

        response = self.client.get(
            self.list_url,
            {"is_active": "wrong"},
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

    def test_single_choice_requires_one_correct_option(self):
        self.client.force_authenticate(self.teacher)

        data = self.valid_question_data()

        data["options"][1]["is_correct"] = True

        response = self.client.post(
            self.list_url,
            data,
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

    def test_choice_question_requires_at_least_two_options(self):
        self.client.force_authenticate(self.teacher)

        data = self.valid_question_data()
        data["options"] = [
            {
                "text": "Единственный вариант",
                "is_correct": True,
                "order": 0,
            }
        ]

        response = self.client.post(
            self.list_url,
            data,
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

    def test_text_question_does_not_accept_options(self):
        self.client.force_authenticate(self.teacher)

        response = self.client.post(
            self.list_url,
            {
                "title": "Текстовый вопрос",
                "question_type": "text",
                "points": 1,
                "options": [
                    {
                        "text": "Вариант",
                        "is_correct": False,
                        "order": 0,
                    }
                ],
            },
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

    def test_duplicate_option_text_is_rejected(self):
        self.client.force_authenticate(self.teacher)

        data = self.valid_question_data()
        data["options"][1]["text"] = data["options"][0]["text"]

        response = self.client.post(
            self.list_url,
            data,
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

    def test_question_without_title_is_rejected(self):
        self.client.force_authenticate(self.teacher)

        data = self.valid_question_data()
        data["title"] = "   "

        response = self.client.post(
            self.list_url,
            data,
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )