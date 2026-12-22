"""Tests for distributed scale infrastructure: Valkey/Redis store, S3 storage, worker, PgBouncer, and SSE."""

from dataclasses import replace
import json
import socket
import threading

from fastapi.testclient import TestClient
import httpx
import pytest
from sqlalchemy.pool import NullPool

from app.core.config import settings
from app.core.distributed_store import InMemoryKeyValueStore, RespRedisClient
from app.core.metrics import MetricsCollector
from app.db.session import _build_engine
from app.ingestion.object_storage import LocalObjectStorage, ObjectStorageError, S3ObjectStorage
from app.ingestion.state_machine import IngestionJobManager, IngestionState
from app.ingestion.worker import process_distributed_task
from app.rag.cache import TenantScopedAnswerCache
from app.rag.evidence_first import EvidenceFirstResult
from app.rag.routes import get_llm
from main import app


def test_in_memory_kv_store_ttl_and_list_queue():
    store = InMemoryKeyValueStore()
    assert store.ping() is True
    assert store.incr_with_ttl("rl:user1", 60) == 1
    assert store.incr_with_ttl("rl:user1", 60) == 2

    store.lpush("q:ingest", '{"job": 1}')
    store.lpush("q:ingest", '{"job": 2}')
    assert store.llen("q:ingest") == 2
    assert store.rpop("q:ingest") == '{"job": 1}'
    assert store.rpop("q:ingest") == '{"job": 2}'
    assert store.rpop("q:ingest") is None


def test_resp_redis_client_speaks_resp2_over_tcp():
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.bind(("127.0.0.1", 0))
    srv.listen(2)
    port = srv.getsockname()[1]

    def _serve():
        for _ in range(2):
            conn, _ = srv.accept()
            with conn:
                data = conn.recv(1024)
                if b"PING" in data:
                    conn.sendall(b"+PONG\r\n")
                elif b"INCR" in data:
                    conn.sendall(b":1\r\n")

    t = threading.Thread(target=_serve, daemon=True)
    t.start()
    try:
        client = RespRedisClient(f"redis://127.0.0.1:{port}/0")
        assert client.ping() is True
        assert client.execute("INCR", "k") == 1
    finally:
        srv.close()


def test_local_and_s3_object_storage(tmp_path):
    local = LocalObjectStorage(root_dir=tmp_path)
    with pytest.raises(ObjectStorageError):
        local.put_bytes("../escape.txt", b"bad")

    key = local.put_bytes("tenant-a/doc1.txt", b"hello enterprise")
    assert local.exists(key) is True
    assert local.get_bytes(key) == b"hello enterprise"
    local.delete(key)
    assert local.exists(key) is False

    seen = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append((request.method, str(request.url), request.headers.get("Authorization", "")))
        if request.method == "PUT":
            return httpx.Response(200)
        if request.method == "GET":
            return httpx.Response(200, content=b"s3-payload")
        if request.method == "HEAD":
            return httpx.Response(200)
        return httpx.Response(204)

    s3 = S3ObjectStorage(
        endpoint_url="https://s3.example.internal",
        bucket="rag-bucket",
        access_key_id="AKIAEXAMPLE",
        secret_access_key="SECRETEXAMPLE",
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
    )
    s3.put_bytes("uploads/t1/file.txt", b"s3-payload", content_type="text/plain")
    assert s3.exists("uploads/t1/file.txt") is True
    assert s3.get_bytes("uploads/t1/file.txt") == b"s3-payload"
    s3.delete("uploads/t1/file.txt")
    assert len(seen) == 4
    assert all("AWS4-HMAC-SHA256" in auth for _, _, auth in seen)


def test_semantic_normalization_and_tenant_isolation_in_answer_cache():
    cache = TenantScopedAnswerCache()
    k1 = cache.build_key(
        tenant_id="tenant-a",
        role="employee",
        department="hr",
        use_db=False,
        top_k=3,
        question="Chính sách nghỉ phép?",
    )
    k2 = cache.build_key(
        tenant_id="tenant-a",
        role="employee",
        department="hr",
        use_db=False,
        top_k=3,
        question="  chính   sách nghỉ phép  ",
    )
    k_other_tenant = cache.build_key(
        tenant_id="tenant-b",
        role="employee",
        department="hr",
        use_db=False,
        top_k=3,
        question="Chính sách nghỉ phép?",
    )
    assert k1 == k2
    assert k1 != k_other_tenant


def test_distributed_ingestion_worker_processes_object_storage_task(tmp_path):
    storage = LocalObjectStorage(root_dir=tmp_path)
    obj_key = storage.put_bytes("uploads/t1/policy.txt", "Chính sách bảo mật nội bộ.\nQuy định rõ ràng.".encode("utf-8"))
    mgr = IngestionJobManager()
    job, created = mgr.enqueue(tenant_id="t1", source_file="policy.txt", idempotency_key="abc-123")
    assert created is True

    doc_id, total_chunks = process_distributed_task(
        {
            "job_id": job.job_id,
            "object_key": obj_key,
            "source_file": "policy.txt",
            "extension": ".txt",
            "tenant_id": "t1",
            "persist_to_db": False,
        },
        storage=storage,
        job_manager=mgr,
    )
    assert doc_id is None
    assert total_chunks >= 1
    assert mgr.get(job.job_id).state == IngestionState.COMPLETED


def test_pgbouncer_nullpool_engine_builder(monkeypatch):
    from app.db import session as session_mod

    monkeypatch.setattr(session_mod, "settings", replace(settings, db_use_pgbouncer=True))
    engine = session_mod._build_engine("postgresql+psycopg://user:pass@127.0.0.1:6432/db")
    assert isinstance(engine.pool, NullPool)
    engine.dispose()


def test_metrics_sync_returns_false_without_redis():
    m = MetricsCollector()
    m.record_http(200, 12.5)
    assert m.sync_to_distributed_store() is False


class _StreamStubLLM:
    llm_model = "stream-stub"

    def generate(self, prompt: str, *, system: str = "", temperature: float = 0.1, json_mode: bool = False) -> str:
        # Return valid JSON matching the exact evidence quote for leave policy
        return json.dumps(
            {
                "claims": [
                    {
                        "statement": "Nhân viên chính thức được hưởng 12 ngày phép năm có lương.",
                        "evidence_id": "public_hr_leave_policy.txt#chunk-0",
                        "quote": "Nhân viên chính thức tại ABC Corporation được hưởng 12 ngày nghỉ phép năm có nguyên lương",
                    }
                ]
            },
            ensure_ascii=False,
        )


def test_rag_ask_sse_stream_emits_status_result_and_done():
    app.dependency_overrides[get_llm] = lambda: _StreamStubLLM()
    try:
        client = TestClient(app)
        resp = client.post(
            "/api/v1/rag/ask/stream",
            json={"question": "Nhân viên chính thức được nghỉ phép mấy ngày?", "top_k": 3, "use_db": False},
        )
        assert resp.status_code == 200
        assert "text/event-stream" in resp.headers["content-type"]
        body = resp.text
        assert "event: status" in body
        assert "event: result" in body
        assert "event: done" in body
    finally:
        app.dependency_overrides.clear()


def test_embedding_batching_bounds_batch_size():
    from app.ai.batching import embed_texts_in_batches

    batches_seen = []

    class _BatchEmbedder:
        def embed(self, texts):
            batches_seen.append(list(texts))
            return [[0.5, 0.5] for _ in texts]

    vecs = embed_texts_in_batches(_BatchEmbedder(), ["a", "b", "c", "d", "e"], batch_size=2)
    assert len(vecs) == 5
    assert [len(b) for b in batches_seen] == [2, 2, 1]


def test_tenant_cache_version_bump_invalidates_keys():
    cache = TenantScopedAnswerCache()
    v1 = cache.get_tenant_version("tenant-x")
    k1 = cache.build_key(
        tenant_id="tenant-x",
        role="employee",
        department="hr",
        use_db=False,
        top_k=3,
        question="Chính sách nghỉ phép",
        tenant_version=v1,
    )
    v2 = cache.bump_tenant_version("tenant-x")
    k2 = cache.build_key(
        tenant_id="tenant-x",
        role="employee",
        department="hr",
        use_db=False,
        top_k=3,
        question="Chính sách nghỉ phép",
        tenant_version=v2,
    )
    assert v2 > v1
    assert k1 != k2


def test_celery_task_shim_executes_object_storage_payload(tmp_path, monkeypatch):
    from app.ingestion import object_storage as obj_mod
    from app.tasks.ingestion import ingest_document_task

    storage = LocalObjectStorage(root_dir=tmp_path)
    obj_key = storage.put_bytes("uploads/t-celery/guide.txt", "Tài liệu kiến trúc Celery + MinIO.".encode("utf-8"))
    monkeypatch.setattr("app.ingestion.worker.get_object_storage", lambda: storage)

    res = ingest_document_task.delay(
        {
            "job_id": "job-celery-1",
            "object_key": obj_key,
            "source_file": "guide.txt",
            "extension": ".txt",
            "tenant_id": "t-celery",
            "persist_to_db": False,
        }
    )
    assert res["status"] == "completed"
    assert res["total_chunks"] >= 1


def test_admin_scale_status_endpoint_reports_topology():
    client = TestClient(app)
    res = client.get("/api/v1/admin/scale-status", headers={"X-Demo-Role": "admin"})
    assert res.status_code == 200
    body = res.json()
    assert "queue_backend" in body
    assert "celery_available" in body
    assert "object_storage_backend" in body
    assert "pgbouncer_enabled" in body
    assert "read_replica_configured" in body
