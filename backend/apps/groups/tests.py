from django.urls import reverse

from rest_framework import status
from rest_framework.test import APITestCase

from apps.users.models import User

from .models import StudyGroup


class StudyGroupAPITests(APITestCase):
    def setUp(self):
        self.admin = User.objects.create_user(
            username="groups_admin",
            password="TestPassword123!",
            role=User.Role.ADMIN,
        )

        self.teacher = User.objects.create_user(
            username="groups_teacher",
            password="TestPassword123!",
            first_name="John",
            last_name="Teacher",
            role=User.Role.TEACHER,
        )

        self.second_teacher = User.objects.create_user(
            username="groups_teacher_2",
            password="TestPassword123!",
            role=User.Role.TEACHER,
        )

        self.other_teacher = User.objects.create_user(
            username="groups_other_teacher",
            password="TestPassword123!",
            role=User.Role.TEACHER,
        )

        self.student = User.objects.create_user(
            username="groups_student",
            password="TestPassword123!",
            first_name="Alex",
            last_name="Student",
            role=User.Role.STUDENT,
        )

        self.second_student = User.objects.create_user(
            username="groups_student_2",
            password="TestPassword123!",
            role=User.Role.STUDENT,
        )

        self.group = StudyGroup.objects.create(
            name="Group A",
            description="First study group",
            teacher=self.teacher,
        )

        self.group.teachers.add(self.teacher, self.second_teacher)
        self.group.students.add(self.student)

        self.other_group = StudyGroup.objects.create(
            name="Group B",
            teacher=self.other_teacher,
        )

        self.other_group.students.add(self.second_student)

        self.list_url = reverse("study-group-list")
        self.detail_url = reverse(
            "study-group-detail",
            kwargs={"pk": self.group.pk},
        )

    def authenticate(self, user):
        self.client.force_authenticate(user=user)

    def test_admin_can_list_all_groups(self):
        self.authenticate(self.admin)

        response = self.client.get(self.list_url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["count"], 2)
        self.assertEqual(len(self.get_results(response)), 2)

    def test_teacher_can_list_assigned_groups(self):
        self.authenticate(self.teacher)

        response = self.client.get(self.list_url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        results = self.get_results(response)
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]["id"], self.group.id)
    def test_additional_teacher_can_list_assigned_group(self):
        self.authenticate(self.second_teacher)

        response = self.client.get(self.list_url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        results = self.get_results(response)
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]["id"], self.group.id)   

    def test_teacher_cannot_see_unassigned_group(self):
        self.authenticate(self.teacher)

        response = self.client.get(
            reverse(
                "study-group-detail",
                kwargs={"pk": self.other_group.pk},
            )
        )

        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_student_can_list_only_own_groups(self):
        self.authenticate(self.student)

        response = self.client.get(self.list_url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        results = self.get_results(response)
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]["id"], self.group.id)

    def test_student_cannot_see_other_group(self):
        self.authenticate(self.student)

        response = self.client.get(
            reverse(
                "study-group-detail",
                kwargs={"pk": self.other_group.pk},
            )
        )

        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_anonymous_user_cannot_list_groups(self):
        response = self.client.get(self.list_url)

        self.assertEqual(
            response.status_code,
            status.HTTP_401_UNAUTHORIZED,
        )

    def test_admin_can_create_group(self):
        self.authenticate(self.admin)

        response = self.client.post(
            self.list_url,
            {
                "name": "New Group",
                "description": "Created by admin",
                "teacher": self.teacher.pk,
                "teachers": [self.second_teacher.pk],
                "students": [self.student.pk, self.second_student.pk],
                "is_active": True,
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

        group = StudyGroup.objects.get(name="New Group")

        self.assertEqual(group.teacher_id, self.teacher.pk)
        self.assertEqual(group.teachers.count(), 2)
        self.assertEqual(group.students.count(), 2)
        self.assertTrue(
            group.teachers.filter(pk=self.teacher.pk).exists()
        )

    def test_admin_can_create_group_with_no_students(self):
        self.authenticate(self.admin)

        response = self.client.post(
            self.list_url,
            {
                "name": "Empty Group",
                "teacher": self.teacher.pk,
                "students": [],
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

        group = StudyGroup.objects.get(name="Empty Group")
        self.assertEqual(group.students.count(), 0)

    def test_teacher_cannot_create_group(self):
        self.authenticate(self.teacher)

        response = self.client.post(
            self.list_url,
            {
                "name": "Forbidden Group",
                "teacher": self.teacher.pk,
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_student_cannot_create_group(self):
        self.authenticate(self.student)

        response = self.client.post(
            self.list_url,
            {
                "name": "Forbidden Group",
                "teacher": self.teacher.pk,
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_admin_can_update_group(self):
        self.authenticate(self.admin)

        response = self.client.patch(
            self.detail_url,
            {
                "name": "Updated Group",
                "students": [
                    self.student.pk,
                    self.second_student.pk,
                ],
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)

        self.group.refresh_from_db()

        self.assertEqual(self.group.name, "Updated Group")
        self.assertEqual(self.group.students.count(), 2)

    def test_teacher_cannot_update_group(self):
        self.authenticate(self.teacher)

        response = self.client.patch(
            self.detail_url,
            {"name": "Changed by teacher"},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

        self.group.refresh_from_db()
        self.assertEqual(self.group.name, "Group A")

    def test_student_cannot_update_group(self):
        self.authenticate(self.student)

        response = self.client.patch(
            self.detail_url,
            {"name": "Changed by student"},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_admin_can_delete_group(self):
        self.authenticate(self.admin)

        response = self.client.delete(self.detail_url)

        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
        self.assertFalse(
            StudyGroup.objects.filter(pk=self.group.pk).exists()
        )

    def test_teacher_cannot_delete_group(self):
        self.authenticate(self.teacher)

        response = self.client.delete(self.detail_url)

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertTrue(
            StudyGroup.objects.filter(pk=self.group.pk).exists()
        )

    def test_student_cannot_delete_group(self):
        self.authenticate(self.student)

        response = self.client.delete(self.detail_url)

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_inactive_teacher_cannot_be_assigned(self):
        self.authenticate(self.admin)

        self.other_teacher.is_active = False
        self.other_teacher.save(update_fields=["is_active"])

        response = self.client.post(
            self.list_url,
            {
                "name": "Invalid Group",
                "teacher": self.teacher.pk,
                "teachers": [self.other_teacher.pk],
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_student_cannot_be_assigned_as_teacher(self):
        self.authenticate(self.admin)

        response = self.client.post(
            self.list_url,
            {
                "name": "Invalid Group",
                "teacher": self.student.pk,
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_teacher_cannot_be_assigned_as_student(self):
        self.authenticate(self.admin)

        response = self.client.post(
            self.list_url,
            {
                "name": "Invalid Group",
                "teacher": self.teacher.pk,
                "students": [self.second_teacher.pk],
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_duplicate_teachers_are_rejected(self):
        self.authenticate(self.admin)

        response = self.client.post(
            self.list_url,
            {
                "name": "Duplicate Teachers",
                "teacher": self.teacher.pk,
                "teachers": [
                    self.second_teacher.pk,
                    self.second_teacher.pk,
                ],
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_duplicate_students_are_rejected(self):
        self.authenticate(self.admin)

        response = self.client.post(
            self.list_url,
            {
                "name": "Duplicate Students",
                "teacher": self.teacher.pk,
                "students": [
                    self.student.pk,
                    self.student.pk,
                ],
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_primary_teacher_is_added_to_teachers_list(self):
        self.authenticate(self.admin)

        response = self.client.post(
            self.list_url,
            {
                "name": "Primary Teacher Group",
                "teacher": self.teacher.pk,
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

        group = StudyGroup.objects.get(name="Primary Teacher Group")

        self.assertTrue(
            group.teachers.filter(pk=self.teacher.pk).exists()
        )

    def test_group_search_by_name(self):
        self.authenticate(self.admin)

        response = self.client.get(
            self.list_url,
            {"search": "Group A"},
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        results = self.get_results(response)
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]["name"], "Group A")

    def test_group_ordering_by_name(self):
        self.authenticate(self.admin)

        response = self.client.get(
            self.list_url,
            {"ordering": "name"},
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)

        results = self.get_results(response)
        names = [item["name"] for item in results]

        self.assertEqual(names, sorted(names))

    def test_group_response_contains_related_information(self):
        self.authenticate(self.admin)

        response = self.client.get(self.detail_url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["teacher_name"], "John Teacher")
        self.assertEqual(response.data["students_count"], 1)
        self.assertIn("teachers_names", response.data)
        self.assertIn("created_at", response.data)
        self.assertIn("updated_at", response.data)
    def get_results(self, response):
        self.assertIn("results", response.data)
        return response.data["results"]