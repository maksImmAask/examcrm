from io import StringIO

from django.core.management import call_command
from django.test import TestCase

from apps.exams.models import ExamAssignment, ExamPublication
from apps.users.models import User


class SeedDemoTests(TestCase):

    def test_seed_is_repeatable(self):
        call_command("seed_demo", stdout=StringIO())
        call_command("seed_demo", stdout=StringIO())

        self.assertEqual(User.objects.filter(role="admin").count(), 1)
        self.assertEqual(User.objects.filter(role="teacher").count(), 2)
        self.assertEqual(User.objects.filter(role="student").count(), 3)
        self.assertEqual(ExamPublication.objects.count(), 1)
        self.assertEqual(ExamAssignment.objects.count(), 3)
        self.assertTrue(
            User.objects.get(username="student1").check_password("demo12345")
        )
