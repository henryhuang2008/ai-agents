from typing import Any

from celery import Celery
from celery.signals import setup_logging

from app.core.config import get_settings
from app.core.logging import configure_logging


@setup_logging.connect  # type: ignore[untyped-decorator]
def configure_worker_logging(**kwargs: Any) -> None:
    configure_logging()


celery_app = Celery(
    "incident_assistant",
    broker=get_settings().redis_url.get_secret_value(),
    include=["app.workers.tasks"],
)
celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    task_ignore_result=True,
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    worker_prefetch_multiplier=1,
    broker_connection_retry_on_startup=True,
    broker_connection_timeout=3,
    broker_transport_options={"socket_timeout": 3, "socket_connect_timeout": 3},
    timezone="UTC",
    beat_schedule={"dispatch-outbox": {"task": "incident.dispatch_outbox", "schedule": 3.0}},
)
