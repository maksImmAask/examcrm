
from celery import shared_task

from .presence import sweep_stale_presence


@shared_task(
    name="apps.monitoring.tasks.sweep_stale_presence",
    autoretry_for=(Exception,),
    retry_backoff=True,
    max_retries=3,
)
def sweep_stale_presence_task():
    return sweep_stale_presence()
