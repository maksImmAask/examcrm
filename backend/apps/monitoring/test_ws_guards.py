from asgiref.sync import async_to_sync
from channels.db import database_sync_to_async
from channels.testing import WebsocketCommunicator
from django.test import TransactionTestCase, override_settings
from rest_framework_simplejwt.tokens import AccessToken

from apps.attempts.testing import build_published_exam, make_user
from apps.users.models import User
from config.asgi import application


@override_settings(
    CHANNEL_LAYERS={
        "default": {"BACKEND": "channels.layers.InMemoryChannelLayer"},
    },
    ALLOWED_HOSTS=["localhost", "testserver"],
)
class WebSocketGuardTests(TransactionTestCase):

    def setUp(self):
        self.teacher = make_user("wg_teacher", "teacher")
        self.student = make_user("wg_student", "student")
        self.data = build_published_exam(self.teacher, [self.student])

    def communicator(self):
        token = str(AccessToken.for_user(self.teacher))
        return WebsocketCommunicator(
            application,
            f"/ws/v1/exams/{self.data.exam.id}/monitor/?token={token}",
            headers=[(b"origin", b"http://localhost")],
        )

    def test_invalid_json_is_rejected_without_closing(self):
        async def scenario():
            ws = self.communicator()
            await ws.connect()
            await ws.receive_json_from()

            await ws.send_to(text_data="{not json")
            error = await ws.receive_json_from()

            await ws.send_json_to({"type": "ping"})
            pong = await ws.receive_json_from()

            await ws.disconnect()
            return error, pong

        error, pong = async_to_sync(scenario)()

        self.assertEqual(error["code"], "invalid_json")
        self.assertEqual(pong["type"], "pong")

    def test_oversized_frame_closes_connection(self):
        async def scenario():
            ws = self.communicator()
            await ws.connect()
            await ws.receive_json_from()

            await ws.send_to(text_data="x" * 5000)
            output = await ws.receive_output(timeout=3)

            await ws.wait()
            return output

        output = async_to_sync(scenario)()

        self.assertEqual(output["type"], "websocket.close")
        self.assertEqual(output["code"], 4413)

    def test_ping_rechecks_account_state(self):
        async def scenario():
            ws = self.communicator()
            await ws.connect()
            await ws.receive_json_from()

            await database_sync_to_async(
                User.objects.filter(pk=self.teacher.pk).update
            )(is_active=False)

            await ws.send_json_to({"type": "ping"})
            output = await ws.receive_output(timeout=3)

            await ws.wait()
            return output

        output = async_to_sync(scenario)()

        self.assertEqual(output["type"], "websocket.close")
        self.assertEqual(output["code"], 4401)

    @override_settings(WS_HEARTBEAT_TIMEOUT_SECONDS=1)
    def test_connection_without_heartbeat_is_closed(self):
        async def scenario():
            ws = self.communicator()
            await ws.connect()
            await ws.receive_json_from()

            output = await ws.receive_output(timeout=5)

            await ws.wait()
            return output

        output = async_to_sync(scenario)()

        self.assertEqual(output["type"], "websocket.close")
        self.assertEqual(output["code"], 4408)
