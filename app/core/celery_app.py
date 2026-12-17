from celery import Celery

from app.core.config import settings


celery_app = Celery(
    "crm",
    broker=settings.redis_url,
    backend=settings.celery_result_backend,
    include=["app.tasks.reminders"],
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",

    timezone="UTC",
    enable_utc=True,

    task_track_started=True,
    broker_connection_retry_on_startup=True,

    beat_schedule={
        "process-task-reminders-every-minute": {
            "task": "app.tasks.reminders.process_due_reminders",
            "schedule": 60.0,
        },
    },
)
