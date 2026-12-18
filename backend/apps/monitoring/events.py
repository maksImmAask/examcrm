import logging
import uuid

from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer
from django.db import transaction
from django.utils import timezone

from apps.attempts.models import Attempt


logger = logging.getLogger(__name__)


MONITOR = "monitor"
BOTH = "both"

EVENT_AUDIENCE = {
    "attempt.started": MONITOR,
    "attempt.progress": MONITOR,
    "attempt.submitted": BOTH,
    "attempt.graded": MONITOR,
    "result.published": BOTH,
}


def build_event(event_name, *, attempt_id, exam_id, version, data=None):
    return {
        "type": event_name,
        "event_id": str(uuid.uuid4()),
        "server_time": timezone.now().isoformat(),
        "attempt_id": str(attempt_id) if attempt_id else None,
        "exam_id": str(exam_id),
        "version": version,
        "data": data or {},
    }


def send_to_groups(groups, payload):
    channel_layer = get_channel_layer()

    if channel_layer is None:
        return

    message = {
        "type": "monitoring.event",
        "payload": payload,
    }

    for group in groups:
        async_to_sync(channel_layer.group_send)(group, message)


def publish_attempt_event(attempt_id, event_name, data=None, audience=None):
    audience = audience or EVENT_AUDIENCE.get(event_name, MONITOR)

    try:
        attempt = (
            Attempt.objects
            .select_related("assignment__publication")
            .get(pk=attempt_id)
        )

        exam_id = attempt.assignment.publication.exam_id

        payload = build_event(
            event_name,
            attempt_id=attempt.id,
            exam_id=exam_id,
            version=attempt.event_version,
            data=data,
        )

        groups = [f"exam_{exam_id}"]

        if audience == BOTH:
            groups.append(f"attempt_{attempt.id}")

        send_to_groups(groups, payload)

        logger.info(
            "event=%s attempt_id=%s version=%s",
            event_name,
            attempt.id,
            attempt.event_version,
        )

    except Exception:
        logger.exception(
            "Failed to publish monitoring event %s for attempt %s",
            event_name,
            attempt_id,
        )


def schedule_attempt_event(attempt_id, event_name, data=None, audience=None):
    event_data = dict(data or {})

    transaction.on_commit(
        lambda: publish_attempt_event(
            attempt_id,
            event_name,
            event_data,
            audience,
        )
    )
