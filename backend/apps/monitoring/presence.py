
import logging
import os
import time

import redis

logger = logging.getLogger(__name__)


PRESENCE_TTL_SECONDS = 60

CONNECTIONS_KEY = "exam_presence:connections"


def get_redis():
    host = os.environ.get("REDIS_HOST", "localhost")

    return redis.Redis(
        host=host,
        port=6379,
        db=3,
        decode_responses=True,
        socket_connect_timeout=3,
        socket_timeout=3,
    )


def get_student_key(exam_id, student_id):
    return f"exam_presence:exam:{exam_id}:student:{student_id}"


def get_connection_key(connection_id):
    return f"exam_presence:connection:{connection_id}"


def find_attempt_id(exam_id, student_id):
    from apps.attempts.models import Attempt

    return (
        Attempt.objects
        .filter(
            assignment__publication__exam_id=exam_id,
            assignment__student_id=student_id,
        )
        .values_list("id", flat=True)
        .first()
    )


def publish_presence_event(exam_id, student_id, event_name):
    from .events import build_event, send_to_groups

    presence = "online" if event_name == "student.online" else "offline"

    try:
        attempt_id = find_attempt_id(exam_id, student_id)

        payload = build_event(
            "presence.changed",
            attempt_id=attempt_id,
            exam_id=exam_id,
            version=None,
            data={
                "student_id": str(student_id),
                "presence": presence,
            },
        )

        send_to_groups([f"exam_{exam_id}"], payload)
    except Exception:
        logger.exception(
            "Failed to publish presence for exam %s student %s",
            exam_id,
            student_id,
        )


REGISTER_SCRIPT = """
local count = redis.call('ZCARD', KEYS[2])

redis.call('ZADD', KEYS[1], ARGV[1], ARGV[4])
redis.call('ZADD', KEYS[2], ARGV[1], ARGV[4])

redis.call(
    'HSET',
    KEYS[3],
    'exam_id', ARGV[2],
    'student_id', ARGV[3]
)

return count
"""


HEARTBEAT_SCRIPT = """
if redis.call('EXISTS', KEYS[3]) == 0 then
    return 0
end

redis.call('ZADD', KEYS[1], ARGV[1], ARGV[2])
redis.call('ZADD', KEYS[2], ARGV[1], ARGV[2])

return 1
"""

REMOVE_SCRIPT = """
if redis.call('EXISTS', KEYS[3]) == 0 then
    redis.call('ZREM', KEYS[1], ARGV[1])
    return {0, '', ''}
end

local exam_id = redis.call('HGET', KEYS[3], 'exam_id')
local student_id = redis.call('HGET', KEYS[3], 'student_id')

redis.call('ZREM', KEYS[1], ARGV[1])
redis.call('ZREM', KEYS[2], ARGV[1])
redis.call('DEL', KEYS[3])

local remaining = redis.call('ZCARD', KEYS[2])

if remaining == 0 then
    return {1, exam_id, student_id}
end

return {0, exam_id, student_id}
"""


SWEEP_REMOVE_SCRIPT = """
local score = redis.call('ZSCORE', KEYS[1], ARGV[1])

if not score or tonumber(score) > tonumber(ARGV[2]) then
    return {0, '', ''}
end

if redis.call('EXISTS', KEYS[3]) == 0 then
    redis.call('ZREM', KEYS[1], ARGV[1])
    return {0, '', ''}
end

local exam_id = redis.call('HGET', KEYS[3], 'exam_id')
local student_id = redis.call('HGET', KEYS[3], 'student_id')

redis.call('ZREM', KEYS[1], ARGV[1])
redis.call('ZREM', KEYS[2], ARGV[1])
redis.call('DEL', KEYS[3])

local remaining = redis.call('ZCARD', KEYS[2])

if remaining == 0 then
    return {1, exam_id, student_id}
end

return {0, exam_id, student_id}
"""


def register_presence(exam_id, student_id, connection_id):
    client = get_redis()

    student_key = get_student_key(exam_id, student_id)
    connection_key = get_connection_key(connection_id)

    now = time.time()

    previous_count = client.eval(
        REGISTER_SCRIPT,
        3,
        CONNECTIONS_KEY,
        student_key,
        connection_key,
        now,
        str(exam_id),
        str(student_id),
        str(connection_id),
    )

    if previous_count == 0:
        publish_presence_event(
            exam_id,
            student_id,
            "student.online",
        )


def refresh_presence(exam_id, student_id, connection_id):
    client = get_redis()

    student_key = get_student_key(exam_id, student_id)
    connection_key = get_connection_key(connection_id)

    now = time.time()

    refreshed = client.eval(
        HEARTBEAT_SCRIPT,
        3,
        CONNECTIONS_KEY,
        student_key,
        connection_key,
        now,
        str(connection_id),
    )

    if not refreshed:
        register_presence(
            exam_id,
            student_id,
            connection_id,
        )


def remove_presence(exam_id, student_id, connection_id):
    client = get_redis()

    student_key = get_student_key(exam_id, student_id)
    connection_key = get_connection_key(connection_id)

    result = client.eval(
        REMOVE_SCRIPT,
        3,
        CONNECTIONS_KEY,
        student_key,
        connection_key,
        str(connection_id),
    )

    became_offline = int(result[0])

    if became_offline:
        publish_presence_event(
            exam_id,
            student_id,
            "student.offline",
        )


def sweep_stale_presence():
    client = get_redis()

    cutoff = time.time() - PRESENCE_TTL_SECONDS

    expired_connections = client.zrangebyscore(
        CONNECTIONS_KEY,
        "-inf",
        cutoff,
    )

    removed = 0
    offline_students = 0

    for connection_id in expired_connections:
        connection_key = get_connection_key(connection_id)

        metadata = client.hgetall(connection_key)

        if not metadata:
            client.zrem(CONNECTIONS_KEY, connection_id)
            removed += 1
            continue

        exam_id = metadata["exam_id"]
        student_id = metadata["student_id"]

        student_key = get_student_key(exam_id, student_id)

        result = client.eval(
            SWEEP_REMOVE_SCRIPT,
            3,
            CONNECTIONS_KEY,
            student_key,
            connection_key,
            connection_id,
            cutoff,
        )

        removed += 1

        if int(result[0]):
            offline_students += 1

            publish_presence_event(
                exam_id,
                student_id,
                "student.offline",
            )

    return {
        "expired_connections": removed,
        "offline_students": offline_students,
    }

def get_online_student_ids(exam_id, student_ids):
    student_ids = list(student_ids)

    if not student_ids:
        return set()

    client = get_redis()
    pipeline = client.pipeline()

    for student_id in student_ids:
        pipeline.zcard(get_student_key(exam_id, student_id))

    results = pipeline.execute()

    return {
        student_id
        for student_id, connection_count in zip(student_ids, results)
        if connection_count > 0
    }