import logging
from datetime import timedelta

from celery import shared_task
from django.conf import settings
from django.utils import timezone

from .models import IdempotencyRecord


logger = logging.getLogger(__name__)


@shared_task(name="apps.answers.tasks.cleanup_idempotency_records")
def cleanup_idempotency_records():
    cutoff = timezone.now() - timedelta(
        hours=settings.IDEMPOTENCY_RETENTION_HOURS,
    )

    deleted, _ = IdempotencyRecord.objects.filter(
        created_at__lt=cutoff,
    ).delete()

    logger.info("operation=idempotency_cleanup deleted=%s", deleted)

    return {"deleted": deleted}
