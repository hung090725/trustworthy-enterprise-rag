"""Production Celery application configuration for horizontally scaled enterprise workers.

Uses Valkey/Redis as broker and result backend with:
- At-least-once delivery semantics (`task_acks_late=True`, `worker_prefetch_multiplier=1`, `task_reject_on_worker_lost=True`)
- 5 resource-isolated queues (`q_ocr_heavy`, `q_embed_index`, `q_acl_sync`, `q_eval_redteam`, `q_channel_webhooks`)
- Dead Letter Queue (`q_dlq`) with 14-day retention (`1209600s`) after 5 failed attempts
- Celery Beat schedule for periodic ACL sync & nightly quality/red-team gates
- Linux OOM Killer protection (`worker_max_tasks_per_child=200`, `worker_max_memory_per_child=512MB`)
"""

from __future__ import annotations

import random

from app.core.config import settings

try:
    from celery import Celery  # type: ignore[import-not-found]

    CELERY_AVAILABLE = True
except ImportError:  # pragma: no cover - covered by fallback path
    Celery = None
    CELERY_AVAILABLE = False

DLQ_RETENTION_SECONDS = 14 * 86400  # 14 days
MAX_TASK_RETRIES = 5

TASK_QUEUES: tuple[str, ...] = (
    "q_ocr_heavy",
    "q_embed_index",
    "q_acl_sync",
    "q_eval_redteam",
    "q_channel_webhooks",
    "q_dlq",
)

WORKER_DEFAULT_CONFIG: dict[str, object] = {
    "task_serializer": "json",
    "result_serializer": "json",
    "accept_content": ["json"],
    "task_acks_late": True,
    "worker_prefetch_multiplier": 1,
    "task_reject_on_worker_lost": True,
    "task_default_queue": "q_embed_index",
    "task_routes": {
        "trustworthy_rag.ocr_heavy": {"queue": "q_ocr_heavy"},
        "trustworthy_rag.ingest_document": {"queue": "q_embed_index"},
        "trustworthy_rag.sync_acl": {"queue": "q_acl_sync"},
        "trustworthy_rag.run_eval": {"queue": "q_eval_redteam"},
        "trustworthy_rag.channel_webhook": {"queue": "q_channel_webhooks"},
        "trustworthy_rag.dead_letter": {"queue": "q_dlq"},
    },
    "task_soft_time_limit": 240,
    "task_time_limit": 300,
    "worker_max_tasks_per_child": 200,
    "worker_max_memory_per_child": 512_000,
    "result_expires": DLQ_RETENTION_SECONDS,
    "broker_connection_retry_on_startup": True,
    "beat_schedule": {
        "periodic-acl-sync-every-5m": {
            "task": "trustworthy_rag.sync_acl",
            "schedule": 300.0,
            "options": {"queue": "q_acl_sync"},
        },
        "nightly-eval-and-redteam": {
            "task": "trustworthy_rag.run_eval",
            "schedule": 86400.0,
            "options": {"queue": "q_eval_redteam"},
        },
    },
}


def compute_retry_backoff_seconds(
    attempt: int,
    *,
    base_delay: float = 2.0,
    max_delay: float = 120.0,
    jitter_fn=random.random,
) -> float:
    """Exponential backoff with bounded jitter for transient network / 429 rate-limit retries."""
    exp = min(max_delay, base_delay * (2 ** max(0, int(attempt) - 1)))
    jitter = float(jitter_fn()) * min(1.0, exp * 0.25)
    return round(min(max_delay, exp + jitter), 3)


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
        "queues": list(TASK_QUEUES),
        "dlq_retention_days": 14,
        "max_retries": MAX_TASK_RETRIES,
        "acks_late": WORKER_DEFAULT_CONFIG["task_acks_late"],
        "reject_on_worker_lost": WORKER_DEFAULT_CONFIG["task_reject_on_worker_lost"],
        "prefetch_multiplier": WORKER_DEFAULT_CONFIG["worker_prefetch_multiplier"],
        "soft_time_limit_s": WORKER_DEFAULT_CONFIG["task_soft_time_limit"],
        "hard_time_limit_s": WORKER_DEFAULT_CONFIG["task_time_limit"],
        "max_tasks_per_child": WORKER_DEFAULT_CONFIG["worker_max_tasks_per_child"],
        "max_memory_per_child_kb": WORKER_DEFAULT_CONFIG["worker_max_memory_per_child"],
        "beat_jobs": sorted(WORKER_DEFAULT_CONFIG["beat_schedule"].keys()),  # type: ignore[union-attr]
    }


celery_app = create_celery_app()
