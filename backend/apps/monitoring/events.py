
import logging

from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer
from django.db import transaction
from django.utils import timezone

from apps.attempts.models import Attempt


logger = logging.getLogger(__name__)


def publish_attempt_event(attempt_id, event_name, extra=None):
    try:
        attempt = (
            Attempt.objects
            .select_related("assignment__publication__exam")
            .get(pk=attempt_id)
        )

        exam_id = attempt.assignment.publication.exam_id

        payload = {
            "type": event_name,
            "attempt_id": str(attempt.id),
            "exam_id": str(exam_id),
            "status": attempt.status,
            "event_version": attempt.event_version,
            "occurred_at": timezone.now().isoformat(),
        }

        if extra:
            payload.update(extra)

        channel_layer = get_channel_layer()

        if channel_layer is None:
            return

        event = {
            "type": "monitoring.event",
            "payload": payload,
        }

        async_to_sync(channel_layer.group_send)(
            f"attempt_{attempt.id}",
            event,
        )

        async_to_sync(channel_layer.group_send)(
            f"exam_{exam_id}",
            event,
        )

    except Exception:
        logger.exception(
            "Failed to publish monitoring event for attempt %s",
            attempt_id,
        )


def schedule_attempt_event(attempt_id, event_name, extra=None):
    event_extra = dict(extra or {})

    transaction.on_commit(
        lambda: publish_attempt_event(
            attempt_id,
            event_name,
            event_extra,
        )
    )
