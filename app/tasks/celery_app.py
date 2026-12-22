"""Optional Celery application configuration for horizontally scaled ingestion workers.

Uses Valkey/Redis as broker and result backend with at-least-once delivery semantics
(task_acks_late=True, worker_prefetch_multiplier=1). Gracefully degrades if the
optional `celery` package is not installed in lightweight local environments.
"""

from __future__ import annotations

from app.core.config import settings

try:
    from celery import Celery  # type: ignore[import-not-found]

    CELERY_AVAILABLE = True
except ImportError:  # pragma: no cover - covered by fallback path
    Celery = None
    CELERY_AVAILABLE = False


def create_celery_app():
    if not CELERY_AVAILABLE:
        return None
    broker = settings.redis_url or "redis://127.0.0.1:6379/0"
    app = Celery("trustworthy_rag_worker", broker=broker, backend=broker)
    app.conf.update(
        task_serializer="json",
        result_serializer="json",
        accept_content=["json"],
        task_acks_late=True,
        worker_prefetch_multiplier=1,
        task_reject_on_worker_lost=True,
        task_default_queue="ingestion",
        broker_connection_retry_on_startup=True,
    )
    return app


celery_app = create_celery_app()
