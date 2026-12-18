
import asyncio
import json

from channels.db import database_sync_to_async
from channels.generic.websocket import AsyncJsonWebsocketConsumer
from django.conf import settings
from django.contrib.auth import get_user_model
from django.utils import timezone

from apps.attempts.models import Attempt
from apps.exams.models import Exam
from .presence import (
    register_presence,
    refresh_presence,
    remove_presence,
)

class GuardedConsumer(AsyncJsonWebsocketConsumer):

    heartbeat_task = None

    async def receive(self, text_data=None, bytes_data=None, **kwargs):
        if bytes_data is not None or text_data is None:
            await self.send_json({"type": "error", "code": "unsupported_frame"})
            return

        if len(text_data.encode("utf-8")) > settings.WS_MAX_MESSAGE_BYTES:
            await self.close(code=4413)
            return

        try:
            content = json.loads(text_data)
        except ValueError:
            await self.send_json({"type": "error", "code": "invalid_json"})
            return

        if not isinstance(content, dict):
            await self.send_json({"type": "error", "code": "invalid_message"})
            return

        await self.receive_json(content, **kwargs)

    def start_heartbeat_watch(self):
        self.last_heartbeat = asyncio.get_running_loop().time()
        self.heartbeat_task = asyncio.create_task(self.watch_heartbeat())

    def touch_heartbeat(self):
        self.last_heartbeat = asyncio.get_running_loop().time()

    async def watch_heartbeat(self):
        timeout = settings.WS_HEARTBEAT_TIMEOUT_SECONDS
        loop = asyncio.get_running_loop()

        try:
            while True:
                await asyncio.sleep(min(timeout, 10))

                if loop.time() - self.last_heartbeat > timeout:
                    await self.close(code=4408)
                    return
        except asyncio.CancelledError:
            pass

    def stop_heartbeat_watch(self):
        if self.heartbeat_task is not None:
            self.heartbeat_task.cancel()
            self.heartbeat_task = None

    @database_sync_to_async
    def reload_user(self, user_id):
        return (
            get_user_model().objects
            .filter(pk=user_id, is_active=True)
            .first()
        )

    async def ensure_access(self):
        user = await self.reload_user(self.user_id)

        if user is None:
            await self.close(code=4401)
            return False

        if not await self.check_access(user):
            await self.close(code=4403)
            return False

        return True


class AttemptMonitoringConsumer(GuardedConsumer):

    async def check_access(self, user):
        access = await self.get_attempt_access(
            self.attempt_id,
            user.id,
            user.role,
        )
        return access is not None

    async def connect(self):
        user = self.scope.get("user")

        if not user or not user.is_authenticated:
            await self.close(code=4401)
            return

        if not user.is_active:
            await self.close(code=4401)
            return

        access = await self.get_attempt_access(
            self.scope["url_route"]["kwargs"]["attempt_id"],
            user.id,
            user.role,
        )

        if not access:
            await self.close(code=4403)
            return

        self.attempt_id = access["attempt_id"]
        self.exam_id = access["exam_id"]
        self.role = access["role"]
        self.user_id = user.id

        self.attempt_group = f"attempt_{self.attempt_id}"
        self.exam_group = f"exam_{self.exam_id}"

        if self.role == "student":
            await self.channel_layer.group_add(
                self.attempt_group,
                self.channel_name,
            )
        else:
            await self.channel_layer.group_add(
                self.exam_group,
                self.channel_name,
            )

        await self.accept()
        self.start_heartbeat_watch()

        if self.role == "student":
            self.student_id = user.id
            self.presence_registered = True

            await database_sync_to_async(register_presence)(
                self.exam_id,
                self.student_id,
                self.channel_name,
            )

        await self.send_json({
            "type": "connection.ready",
            "attempt_id": self.attempt_id,
            "exam_id": self.exam_id,
            "role": self.role,
            "event_version": access["event_version"],
            "server_time": timezone.now().isoformat(),
        })

    async def disconnect(self, close_code):
        self.stop_heartbeat_watch()

        if getattr(self, "presence_registered", False):
            await database_sync_to_async(remove_presence)(
                self.exam_id,
                self.student_id,
                self.channel_name,
            )
        if hasattr(self, "attempt_group"):
            await self.channel_layer.group_discard(
                self.attempt_group,
                self.channel_name,
            )

        if hasattr(self, "exam_group"):
            await self.channel_layer.group_discard(
                self.exam_group,
                self.channel_name,
            )

    async def receive_json(self, content, **kwargs):
        if content.get("type") == "ping":
            if not await self.ensure_access():
                return

            self.touch_heartbeat()

            if getattr(self, "presence_registered", False):
                await database_sync_to_async(refresh_presence)(
                    self.exam_id,
                    self.student_id,
                    self.channel_name,
                )

            await self.send_json({
                "type": "pong",
                "server_time": timezone.now().isoformat(),
            })
            return
        await self.send_json({
            "type": "error",
            "code": "unsupported_event",
        })

    async def monitoring_event(self, event):
        await self.send_json(event["payload"])

    @database_sync_to_async
    def get_attempt_access(self, attempt_id, user_id, role):
        try:
            attempt = (
                Attempt.objects
                .select_related(
                    "assignment",
                    "assignment__student",
                    "assignment__publication",
                    "assignment__publication__exam",
                )
                .get(pk=attempt_id)
            )
        except (Attempt.DoesNotExist, ValueError, TypeError):
            return None

        exam = attempt.assignment.publication.exam

        if role == "student":
            if attempt.assignment.student_id != user_id:
                return None
        elif role == "teacher":
            if exam.owner_id != user_id:
                return None
        elif role != "admin":
            return None

        return {
            "attempt_id": str(attempt.id),
            "exam_id": str(exam.id),
            "role": role,
            "event_version": attempt.event_version,
        }


class ExamMonitoringConsumer(GuardedConsumer):

    async def check_access(self, user):
        access = await self.get_exam_access(self.exam_id, user.id, user.role)
        return access is not None

    async def connect(self):
        user = self.scope.get("user")

        if not user or not user.is_authenticated:
            await self.close(code=4401)
            return

        if not user.is_active:
            await self.close(code=4401)
            return

        exam_access = await self.get_exam_access(
            self.scope["url_route"]["kwargs"]["exam_id"],
            user.id,
            user.role,
        )

        if not exam_access:
            await self.close(code=4403)
            return

        self.exam_id = exam_access["exam_id"]
        self.user_id = user.id
        self.exam_group = f"exam_{self.exam_id}"

        await self.channel_layer.group_add(
            self.exam_group,
            self.channel_name,
        )

        await self.accept()
        self.start_heartbeat_watch()

        await self.send_json({
            "type": "connection.ready",
            "exam_id": self.exam_id,
            "role": user.role,
            "server_time": timezone.now().isoformat(),
        })

    async def disconnect(self, close_code):
        self.stop_heartbeat_watch()

        if hasattr(self, "exam_group"):
            await self.channel_layer.group_discard(
                self.exam_group,
                self.channel_name,
            )

    async def receive_json(self, content, **kwargs):
        if content.get("type") == "ping":
            if not await self.ensure_access():
                return

            self.touch_heartbeat()

            await self.send_json({
                "type": "pong",
                "server_time": timezone.now().isoformat(),
            })
            return

        await self.send_json({
            "type": "error",
            "code": "unsupported_event",
        })

    async def monitoring_event(self, event):
        await self.send_json(event["payload"])

    @database_sync_to_async
    def get_exam_access(self, exam_id, user_id, role):
        try:
            exam = Exam.objects.only(
                "id",
                "owner_id",
            ).get(pk=exam_id)
        except (Exam.DoesNotExist, ValueError, TypeError):
            return None

        if role == "teacher":
            if exam.owner_id != user_id:
                return None
        elif role != "admin":
            return None

        return {
            "exam_id": str(exam.id),
        }
