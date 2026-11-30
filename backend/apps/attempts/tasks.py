
import logging

from celery import shared_task
from django.db import transaction
from django.utils import timezone

from .models import Attempt
from .services import finalize_attempt_locked


logger = logging.getLogger(__name__)


@shared_task(
    bind=True,
    name="apps.attempts.tasks.finalize_expired_attempts",
    max_retries=3,
    default_retry_delay=30,
)
def finalize_expired_attempts(self, batch_size=200):
    if not isinstance(batch_size, int) or isinstance(batch_size, bool) or batch_size < 1:
        raise ValueError("batch_size must be a positive integer.")

    now = timezone.now()

    expired_ids = list(
        Attempt.objects.filter(
            status=Attempt.Status.IN_PROGRESS,
            deadline_at__lte=now,
        )
        .order_by("deadline_at")
        .values_list("id", flat=True)[:batch_size]
    )

    completed = 0
    skipped = 0
    failed = 0

    for attempt_id in expired_ids:
        try:
            with transaction.atomic():
                attempt = (
                    Attempt.objects
                    .select_for_update()
                    .filter(
                        pk=attempt_id,
                        status=Attempt.Status.IN_PROGRESS,
                        deadline_at__lte=now,
                    )
                    .first()
                )

                if attempt is None:
                    skipped += 1
                    continue

                finalize_attempt_locked(
                    attempt,
                    now=now,
                )

                completed += 1

        except Exception:
            failed += 1

            logger.exception(
                "Failed to finalize expired attempt %s",
                attempt_id,
            )

    result = {
        "scanned": len(expired_ids),
        "completed": completed,
        "skipped": skipped,
        "failed": failed,
    }

    logger.info(
        "Expired attempts processed: scanned=%s completed=%s skipped=%s failed=%s",
        result["scanned"],
        result["completed"],
        result["skipped"],
        result["failed"],
    )

    if failed:
        self.retry(
            exc=RuntimeError(
                f"Failed to finalize {failed} expired attempt(s)."
            ),
            countdown=30,
        )

    return result
