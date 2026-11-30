
import time
import uuid
from unittest.mock import patch

from django.test import SimpleTestCase

from apps.monitoring.presence import (
    PRESENCE_TTL_SECONDS,
    get_redis,
    get_student_key,
    get_connection_key,
    register_presence,
    refresh_presence,
    remove_presence,
    sweep_stale_presence,
)


class PresenceServiceTests(SimpleTestCase):

    def setUp(self):
        self.redis = get_redis()
        self.exam_id = str(uuid.uuid4())
        self.student_id = str(uuid.uuid4())

        self.student_key = get_student_key(
            self.exam_id,
            self.student_id,
        )

        self.connections = []

    def create_connection_id(self):
        connection_id = str(uuid.uuid4())
        self.connections.append(connection_id)
        return connection_id

    def tearDown(self):
        self.redis.delete(self.student_key)

        for connection_id in self.connections:
            self.redis.zrem(
                "exam_presence:connections",
                connection_id,
            )
            self.redis.delete(
                get_connection_key(connection_id)
            )

    @patch("apps.monitoring.presence.publish_presence_event")
    def test_first_connection_publishes_online(self, publish):
        connection_id = self.create_connection_id()

        register_presence(
            self.exam_id,
            self.student_id,
            connection_id,
        )

        publish.assert_called_once_with(
            self.exam_id,
            self.student_id,
            "student.online",
        )

    @patch("apps.monitoring.presence.publish_presence_event")
    def test_second_tab_does_not_publish_duplicate_online(self, publish):
        first_connection = self.create_connection_id()
        second_connection = self.create_connection_id()

        register_presence(
            self.exam_id,
            self.student_id,
            first_connection,
        )

        register_presence(
            self.exam_id,
            self.student_id,
            second_connection,
        )

        self.assertEqual(publish.call_count, 1)

    @patch("apps.monitoring.presence.publish_presence_event")
    def test_closing_one_tab_keeps_student_online(self, publish):
        first_connection = self.create_connection_id()
        second_connection = self.create_connection_id()

        register_presence(
            self.exam_id,
            self.student_id,
            first_connection,
        )

        register_presence(
            self.exam_id,
            self.student_id,
            second_connection,
        )

        publish.reset_mock()

        remove_presence(
            self.exam_id,
            self.student_id,
            first_connection,
        )

        publish.assert_not_called()

        remove_presence(
            self.exam_id,
            self.student_id,
            second_connection,
        )

        publish.assert_called_once_with(
            self.exam_id,
            self.student_id,
            "student.offline",
        )

    @patch("apps.monitoring.presence.publish_presence_event")
    def test_heartbeat_prevents_expiration(self, publish):
        connection_id = self.create_connection_id()

        register_presence(
            self.exam_id,
            self.student_id,
            connection_id,
        )

        publish.reset_mock()

        old_timestamp = time.time() - PRESENCE_TTL_SECONDS - 5

        self.redis.zadd(
            "exam_presence:connections",
            {connection_id: old_timestamp},
        )

        self.redis.zadd(
            self.student_key,
            {connection_id: old_timestamp},
        )

        refresh_presence(
            self.exam_id,
            self.student_id,
            connection_id,
        )

        result = sweep_stale_presence()

        self.assertEqual(result["expired_connections"], 0)
        self.assertEqual(result["offline_students"], 0)
        publish.assert_not_called()

    @patch("apps.monitoring.presence.publish_presence_event")
    def test_sweeper_removes_expired_connection(self, publish):
        connection_id = self.create_connection_id()

        register_presence(
            self.exam_id,
            self.student_id,
            connection_id,
        )

        old_timestamp = time.time() - PRESENCE_TTL_SECONDS - 5

        self.redis.zadd(
            "exam_presence:connections",
            {connection_id: old_timestamp},
        )

        self.redis.zadd(
            self.student_key,
            {connection_id: old_timestamp},
        )

        result = sweep_stale_presence()

        self.assertEqual(result["expired_connections"], 1)
        self.assertEqual(result["offline_students"], 1)

        publish.assert_any_call(
            self.exam_id,
            self.student_id,
            "student.offline",
        )

        self.assertEqual(
            self.redis.zcard(self.student_key),
            0,
        )

    @patch("apps.monitoring.presence.publish_presence_event")
    def test_expiring_one_tab_does_not_mark_student_offline(self, publish):
        first_connection = self.create_connection_id()
        second_connection = self.create_connection_id()

        register_presence(
            self.exam_id,
            self.student_id,
            first_connection,
        )

        register_presence(
            self.exam_id,
            self.student_id,
            second_connection,
        )

        publish.reset_mock()

        old_timestamp = time.time() - PRESENCE_TTL_SECONDS - 5

        self.redis.zadd(
            "exam_presence:connections",
            {first_connection: old_timestamp},
        )

        self.redis.zadd(
            self.student_key,
            {first_connection: old_timestamp},
        )

        result = sweep_stale_presence()

        self.assertEqual(result["expired_connections"], 1)
        self.assertEqual(result["offline_students"], 0)
        publish.assert_not_called()

        self.assertEqual(
            self.redis.zcard(self.student_key),
            1,
        )
