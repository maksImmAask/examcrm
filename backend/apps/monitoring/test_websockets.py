from datetime import timedelta

from asgiref.sync import async_to_sync
from channels.db import database_sync_to_async
from channels.layers import get_channel_layer
from channels.testing import WebsocketCommunicator
from django.contrib.auth import get_user_model
from django.test import TransactionTestCase, override_settings
from django.utils import timezone
from rest_framework_simplejwt.tokens import AccessToken

from apps.attempts.models import Attempt
from apps.exams.models import Exam, ExamPublication, ExamAssignment
from apps.monitoring.events import publish_attempt_event
from config.asgi import application


User = get_user_model()


@override_settings(
    CHANNEL_LAYERS={
        "default": {
            "BACKEND": "channels.layers.InMemoryChannelLayer",
        }
    },
    ALLOWED_HOSTS=["localhost", "testserver"],
)
class AttemptWebSocketTests(TransactionTestCase):

    def setUp(self):
        self.teacher = User.objects.create_user(
            username="ws_teacher",
            password="test-password",
            role="teacher",
        )

        self.other_teacher = User.objects.create_user(
            username="ws_other_teacher",
            password="test-password",
            role="teacher",
        )

        self.admin = User.objects.create_user(
            username="ws_admin",
            password="test-password",
            role="admin",
        )

        self.student = User.objects.create_user(
            username="ws_student",
            password="test-password",
            role="student",
        )

        self.other_student = User.objects.create_user(
            username="ws_other_student",
            password="test-password",
            role="student",
        )

        now = timezone.now()

        self.exam = Exam.objects.create(
            owner=self.teacher,
            name="WebSocket test exam",
            status=Exam.Status.PUBLISHED,
        )

        self.publication = ExamPublication.objects.create(
            exam=self.exam,
            name="WebSocket test exam",
            instructions="Test",
            opens_at=now - timedelta(minutes=10),
            closes_at=now + timedelta(hours=2),
            duration_minutes=60,
            pass_percent=50,
        )

        self.assignment = ExamAssignment.objects.create(
            publication=self.publication,
            student=self.student,
        )

        self.other_assignment = ExamAssignment.objects.create(
            publication=self.publication,
            student=self.other_student,
        )

        self.attempt = Attempt.objects.create(
            assignment=self.assignment,
            status=Attempt.Status.IN_PROGRESS,
            started_at=now,
            deadline_at=now + timedelta(minutes=60),
            event_version=1,
        )

    def get_token(self, user):
        return str(AccessToken.for_user(user))

    def get_path(self, user):
        token = self.get_token(user)
        return f"/ws/attempts/{self.attempt.id}/?token={token}"

    def connect_as(self, user):
        async def scenario():
            communicator = WebsocketCommunicator(
                application,
                self.get_path(user),
                headers=[(b'origin', b'http://localhost')],
            )

            connected, result = await communicator.connect()

            if connected:
                ready_message = await communicator.receive_json_from()
                await communicator.disconnect()
                return connected, result, ready_message

            return connected, result, None

        return async_to_sync(scenario)()

    def test_student_can_connect_to_own_attempt(self):
        connected, _, message = self.connect_as(self.student)

        self.assertTrue(connected)
        self.assertEqual(message["type"], "connection.ready")
        self.assertEqual(message["role"], "student")
        self.assertEqual(
            message["attempt_id"],
            str(self.attempt.id),
        )

    def test_student_cannot_connect_to_another_students_attempt(self):
        token = self.get_token(self.other_student)

        async def scenario():
            communicator = WebsocketCommunicator(
                application,
                f"/ws/attempts/{self.attempt.id}/?token={token}",
                headers=[(b'origin', b'http://localhost')],
            )
            return await communicator.connect()

        connected, close_code = async_to_sync(scenario)()

        self.assertFalse(connected)
        self.assertEqual(close_code, 4403)

    def test_exam_owner_teacher_can_connect(self):
        connected, _, message = self.connect_as(self.teacher)

        self.assertTrue(connected)
        self.assertEqual(message["role"], "teacher")

    def test_other_teacher_cannot_connect(self):
        connected, close_code, _ = self.connect_as(self.other_teacher)

        self.assertFalse(connected)
        self.assertEqual(close_code, 4403)

    def test_admin_can_connect(self):
        connected, _, message = self.connect_as(self.admin)

        self.assertTrue(connected)
        self.assertEqual(message["role"], "admin")

    def test_connection_without_token_is_rejected(self):
        async def scenario():
            communicator = WebsocketCommunicator(
                application,
                f"/ws/attempts/{self.attempt.id}/",
                headers=[(b'origin', b'http://localhost')],
            )
            return await communicator.connect()

        connected, close_code = async_to_sync(scenario)()

        self.assertFalse(connected)
        self.assertEqual(close_code, 4401)

    
    def test_student_receives_attempt_event(self):
        async def scenario():
            communicator = WebsocketCommunicator(
                application,
                self.get_path(self.student),
                headers=[(b"origin", b"http://localhost")],
            )

            connected, _ = await communicator.connect()
            self.assertTrue(connected)

            ready = await communicator.receive_json_from()
            self.assertEqual(ready["type"], "connection.ready")

            await database_sync_to_async(publish_attempt_event)(
                self.attempt.id,
                "attempt.submitted",
                {"status": "submitted", "finish_reason": "manual"},
            )

            event = await communicator.receive_json_from(timeout=3)

            await communicator.disconnect()

            return event

        event = async_to_sync(scenario)()

        self.assertEqual(event["type"], "attempt.submitted")
        self.assertEqual(event["attempt_id"], str(self.attempt.id))
        self.assertEqual(event["data"]["finish_reason"], "manual")
        self.assertIn("event_id", event)
        self.assertIn("server_time", event)
        self.assertIn("version", event)


    def get_exam_path(self, user):
        token = self.get_token(user)
        return f"/ws/v1/exams/{self.exam.id}/monitor/?token={token}"

    def test_exam_owner_can_connect_to_exam_monitor(self):
        async def scenario():
            communicator = WebsocketCommunicator(
                application,
                self.get_exam_path(self.teacher),
                headers=[(b"origin", b"http://localhost")],
            )

            connected, result = await communicator.connect()

            if connected:
                message = await communicator.receive_json_from()
                await communicator.disconnect()
                return connected, result, message

            return connected, result, None

        connected, _, message = async_to_sync(scenario)()

        self.assertTrue(connected)
        self.assertEqual(message["type"], "connection.ready")
        self.assertEqual(message["exam_id"], str(self.exam.id))
        self.assertEqual(message["role"], "teacher")

    def test_admin_can_connect_to_exam_monitor(self):
        async def scenario():
            communicator = WebsocketCommunicator(
                application,
                self.get_exam_path(self.admin),
                headers=[(b"origin", b"http://localhost")],
            )

            connected, result = await communicator.connect()

            if connected:
                message = await communicator.receive_json_from()
                await communicator.disconnect()
                return connected, result, message

            return connected, result, None

        connected, _, message = async_to_sync(scenario)()

        self.assertTrue(connected)
        self.assertEqual(message["role"], "admin")

    def test_other_teacher_cannot_connect_to_exam_monitor(self):
        async def scenario():
            communicator = WebsocketCommunicator(
                application,
                self.get_exam_path(self.other_teacher),
                headers=[(b"origin", b"http://localhost")],
            )
            return await communicator.connect()

        connected, close_code = async_to_sync(scenario)()

        self.assertFalse(connected)
        self.assertEqual(close_code, 4403)

    def test_student_cannot_connect_to_exam_monitor(self):
        async def scenario():
            communicator = WebsocketCommunicator(
                application,
                self.get_exam_path(self.student),
                headers=[(b"origin", b"http://localhost")],
            )
            return await communicator.connect()

        connected, close_code = async_to_sync(scenario)()

        self.assertFalse(connected)
        self.assertEqual(close_code, 4403)

    def test_exam_monitor_receives_attempt_events(self):
        async def scenario():
            communicator = WebsocketCommunicator(
                application,
                self.get_exam_path(self.teacher),
                headers=[(b"origin", b"http://localhost")],
            )

            connected, _ = await communicator.connect()
            self.assertTrue(connected)

            ready = await communicator.receive_json_from()
            self.assertEqual(ready["type"], "connection.ready")

            await database_sync_to_async(publish_attempt_event)(
                self.attempt.id,
                "attempt.progress",
                {
                    "answered_count": 2,
                    "total_questions": 5,
                },
            )

            event = await communicator.receive_json_from(timeout=3)

            await communicator.disconnect()

            return event

        event = async_to_sync(scenario)()

        self.assertEqual(event["type"], "attempt.progress")
        self.assertEqual(event["exam_id"], str(self.exam.id))
        self.assertEqual(event["data"]["answered_count"], 2)
        self.assertEqual(event["data"]["total_questions"], 5)
        self.assertNotIn("answer", event["data"])
        self.assertNotIn("value", event["data"])

    def test_exam_monitor_ping_returns_pong(self):
        async def scenario():
            communicator = WebsocketCommunicator(
                application,
                self.get_exam_path(self.teacher),
                headers=[(b"origin", b"http://localhost")],
            )

            connected, _ = await communicator.connect()
            self.assertTrue(connected)

            await communicator.receive_json_from()
            await communicator.send_json_to({"type": "ping"})

            response = await communicator.receive_json_from()

            await communicator.disconnect()
            return response

        response = async_to_sync(scenario)()

        self.assertEqual(response["type"], "pong")
        self.assertIn("server_time", response)



