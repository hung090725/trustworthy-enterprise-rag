"""Production Celery application configuration for horizontally scaled ingestion workers.

Uses Valkey/Redis as broker and result backend with:
- At-least-once delivery semantics (`task_acks_late=True`, `worker_prefetch_multiplier=1`)
- Linux OOM Killer protection (`worker_max_tasks_per_child=200`, `worker_max_memory_per_child`)
- Bounded execution timeouts (`task_soft_time_limit`, `task_time_limit`)
- Dedicated queues (`ingestion`, `ingestion.dlq`, `evaluation`)

Gracefully degrades if the optional `celery` package is not installed in lightweight local environments.
"""

from __future__ import annotations

from app.core.config import settings

try:
    from celery import Celery  # type: ignore[import-not-found]

    CELERY_AVAILABLE = True
except ImportError:  # pragma: no cover - covered by fallback path
    Celery = None
    CELERY_AVAILABLE = False

WORKER_DEFAULT_CONFIG: dict[str, object] = {
    "task_serializer": "json",
    "result_serializer": "json",
    "accept_content": ["json"],
    "task_acks_late": True,
    "worker_prefetch_multiplier": 1,
    "task_reject_on_worker_lost": True,
    "task_default_queue": "ingestion",
    "task_routes": {
        "trustworthy_rag.ingest_document": {"queue": "ingestion"},
        "trustworthy_rag.dead_letter": {"queue": "ingestion.dlq"},
        "trustworthy_rag.run_eval": {"queue": "evaluation"},
    },
    "task_soft_time_limit": 240,
    "task_time_limit": 300,
    "worker_max_tasks_per_child": 200,
    "worker_max_memory_per_child": 512_000,  # 512 MB per child process to prevent Exit 137 OOM
    "broker_connection_retry_on_startup": True,
}


def create_celery_app():
    if not CELERY_AVAILABLE:
        return None
    broker = settings.redis_url or "redis://127.0.0.1:6379/0"
    app = Celery("trustworthy_rag_worker", broker=broker, backend=broker)
    app.conf.update(**WORKER_DEFAULT_CONFIG)
    return app


def get_worker_topology_summary() -> dict[str, object]:
    """Return operational worker queue topology and memory/timeout guardrails."""
    return {
        "celery_installed": CELERY_AVAILABLE,
        "broker_configured": bool(settings.redis_url),
        "queues": ["ingestion", "ingestion.dlq", "evaluation"],
        "acks_late": WORKER_DEFAULT_CONFIG["task_acks_late"],
        "prefetch_multiplier": WORKER_DEFAULT_CONFIG["worker_prefetch_multiplier"],
        "soft_time_limit_s": WORKER_DEFAULT_CONFIG["task_soft_time_limit"],
        "hard_time_limit_s": WORKER_DEFAULT_CONFIG["task_time_limit"],
        "max_tasks_per_child": WORKER_DEFAULT_CONFIG["worker_max_tasks_per_child"],
        "max_memory_per_child_kb": WORKER_DEFAULT_CONFIG["worker_max_memory_per_child"],
    }


celery_app = create_celery_app()
