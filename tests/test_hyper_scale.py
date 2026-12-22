"""Tests for Hyper-Scale Engineering: Vector Quantization, Incremental Indexing, Event Bus, and OTel Tracing."""

from fastapi.testclient import TestClient

from app.ingestion.incremental import compute_incremental_chunk_diff, sha256_text
from app.ingestion.state_machine import IngestionEventBus, IngestionEventType
from app.observability.tracing import DistributedRagTracer
from app.retrieval.vector_quantization import (
    build_pgvector_oversample_rescore_sql,
    oversample_and_rescore,
    quantize_binary,
    quantize_half_precision,
)
from main import app


def test_vector_quantization_halfvec_binary_and_oversample_rescore():
    vec = [0.123456, -0.654321, 0.5, -0.25] * 16
    half = quantize_half_precision(vec)
    assert len(half) == len(vec)
    assert abs(half[0] - vec[0]) < 0.001

    bits = quantize_binary(vec)
    assert len(bits) == len(vec)
    assert set(bits).issubset({0, 1})

    corpus = [
        ("doc-best", [0.12, -0.65, 0.5, -0.25] * 16),
        ("doc-opposite", [-0.12, 0.65, -0.5, 0.25] * 16),
        ("doc-mid", [0.1, 0.1, 0.1, 0.1] * 16),
    ]
    hits = oversample_and_rescore(query_vec=vec, corpus=corpus, top_k=2, oversample_factor=2)
    assert hits[0].item_id == "doc-best"
    assert hits[0].exact_cosine > 0.99

    sql = build_pgvector_oversample_rescore_sql(oversample_k=100, top_k=10)
    assert "halfvec(768)" in sql and "LIMIT 100" in sql


def test_incremental_chunk_diff_only_embeds_modified_chunks():
    old_chunks = [f"Trang {i}: Nội dung cố định." for i in range(1, 201)]
    prev_hashes = [sha256_text(c) for c in old_chunks]

    new_chunks = list(old_chunks)
    new_chunks[10] = "Trang 11: Nội dung mới vừa cập nhật."
    new_chunks[150] = "Trang 151: Nội dung bổ sung năm 2027."

    plan = compute_incremental_chunk_diff(previous_hashes=prev_hashes, new_chunk_contents=new_chunks)
    assert plan.total_new_chunks == 200
    assert plan.changed_count == 2
    assert plan.reused_count == 198
    assert plan.changed_indices == (10, 150)
    assert plan.savings_ratio == 0.99


def test_event_driven_ingestion_bus_emits_lifecycle_subjects():
    bus = IngestionEventBus()
    for ev_type in (
        IngestionEventType.FILE_UPLOADED,
        IngestionEventType.MALWARE_SCANNED,
        IngestionEventType.PARSED,
        IngestionEventType.DIFF_CHECKED,
        IngestionEventType.EMBEDDED,
        IngestionEventType.INDEXED,
    ):
        bus.publish(event_type=ev_type, tenant_id="t-ev", job_id="job-99")

    events = bus.list_events(tenant_id="t-ev", job_id="job-99")
    assert [e.subject for e in events] == [
        "file.uploaded",
        "malware.scanned",
        "parsed",
        "diff_checked",
        "embedded",
        "indexed",
    ]


def test_distributed_tracer_and_observability_traces_endpoint():
    tracer = DistributedRagTracer()
    tid = tracer.new_trace_id()
    with tracer.start_span(trace_id=tid, name="rag.retrieval", tenant_id="t-tr"):
        pass
    with tracer.start_span(trace_id=tid, name="rag.llm_and_verifier", tenant_id="t-tr"):
        pass
    listed = tracer.list_traces(tenant_id="t-tr")
    assert len(listed) == 1
    assert [s["name"] for s in listed[0]["spans"]] == ["rag.retrieval", "rag.llm_and_verifier"]

    client = TestClient(app)
    res = client.get("/api/v1/admin/observability/traces", headers={"X-Demo-Role": "admin"})
    assert res.status_code == 200
    assert "traces" in res.json()
