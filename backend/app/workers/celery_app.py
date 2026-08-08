"""
Celery application configuration for AURORA-NAV.

Configures Celery with Redis as broker and result backend.
"""
from celery import Celery
from kombu import Queue

from app.core.config import settings


# Create Celery application
celery_app = Celery(
    "aurora_nav",
    broker=settings.REDIS_URL,
    backend=settings.REDIS_URL,
    include=["app.workers.tasks"],
)

# Make this the default app so @shared_task in producer processes (the
# FastAPI web app) binds to THIS app's Redis broker. Without this,
# shared_task falls back to Celery's built-in default app, which points at
# AMQP localhost:5672 — every .delay() from the API then fails with
# "Connection refused".
celery_app.set_default()

# Celery configuration
celery_app.conf.update(
    # Task settings
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,

    # Task execution settings
    task_track_started=True,
    task_time_limit=600,  # 10 minutes max per task
    task_soft_time_limit=540,  # 9 minutes soft limit

    # Result settings
    result_expires=3600,  # Results expire after 1 hour
    result_extended=True,  # Store additional task info

    # Worker settings
    worker_prefetch_multiplier=1,  # Process one task at a time
    worker_concurrency=4,  # Number of concurrent workers

    # Queue configuration
    task_default_queue="default",
    task_queues=(
        Queue("default", routing_key="default"),
        Queue("simulations", routing_key="simulation.#"),
        Queue("ml_training", routing_key="ml.training.#"),
        Queue("exports", routing_key="export.#"),
    ),

    # Task routing
    task_routes={
        "app.workers.tasks.run_simulation_task": {"queue": "simulations"},
        "app.workers.tasks.run_monte_carlo_task": {"queue": "simulations"},
        "app.workers.tasks.train_ml_model_task": {"queue": "ml_training"},
        "app.workers.tasks.export_results_task": {"queue": "exports"},
    },

    # Beat scheduler (for periodic tasks if needed)
    beat_schedule={},
)


# Custom task base class with error handling
class BaseTask(celery_app.Task):
    """Base task with automatic error handling and logging."""

    abstract = True

    def on_failure(self, exc, task_id, args, kwargs, einfo):
        """Handle task failure."""
        import logging
        logger = logging.getLogger(__name__)
        logger.error(f"Task {self.name}[{task_id}] failed: {exc}")
        super().on_failure(exc, task_id, args, kwargs, einfo)

    def on_success(self, retval, task_id, args, kwargs):
        """Handle task success."""
        import logging
        logger = logging.getLogger(__name__)
        logger.info(f"Task {self.name}[{task_id}] completed successfully")
        super().on_success(retval, task_id, args, kwargs)

    def on_retry(self, exc, task_id, args, kwargs, einfo):
        """Handle task retry."""
        import logging
        logger = logging.getLogger(__name__)
        logger.warning(f"Task {self.name}[{task_id}] retrying: {exc}")
        super().on_retry(exc, task_id, args, kwargs, einfo)


# Register the base task
celery_app.Task = BaseTask
