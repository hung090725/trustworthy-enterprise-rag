"""Tests for Phase 2 Reranker and Monitoring/Observability metrics."""

from fastapi.testclient import TestClient

from app.core.metrics import metrics_collector
from app.retrieval.hybrid import EvidenceCandidate, RetrievedEvidence
from app.retrieval.reranker import LexicalPhraseReranker
from main import create_app


def test_lexical_phrase_reranker_promotes_exact_phrase_match() -> None:
    cand_a = RetrievedEvidence(
        candidate=EvidenceCandidate(
            evidence_id="a",
            tenant_id="t1",
            document_id="d1",
            source_file="doc1.txt",
            chunk_index=0,
            content="Quy định chung về ngày phép và nghỉ lễ tại công ty.",
            start_position=0,
            end_position=50,
        ),
        vector_score=0.7,
        lexical_score=0.5,
        rrf_score=0.032,
        rank=1,
    )
    cand_b = RetrievedEvidence(
        candidate=EvidenceCandidate(
            evidence_id="b",
            tenant_id="t1",
            document_id="d2",
            source_file="doc2.txt",
            chunk_index=0,
            content="Nhân sự chính thức được hưởng 12 ngày nghỉ phép năm có lương.",
            start_position=0,
            end_position=60,
        ),
        vector_score=0.69,
        lexical_score=0.5,
        rrf_score=0.031,
        rank=2,
    )

    reranked = LexicalPhraseReranker().rerank("12 ngày nghỉ phép năm", [cand_a, cand_b], top_k=2)
    assert len(reranked) == 2
    assert reranked[0].candidate.evidence_id == "b"
    assert reranked[0].rank == 1
    assert reranked[1].rank == 2


def test_metrics_endpoint_tracks_http_and_rag_counts() -> None:
    metrics_collector.reset()
    client = TestClient(create_app())

    assert client.get("/health").status_code == 200
    assert client.get("/api/v1/ingestion/missing-route").status_code == 404

    metrics_collector.record_rag_outcome("verified")
    metrics_collector.record_rag_outcome("insufficient_evidence")

    resp = client.get("/metrics")
    assert resp.status_code == 200
    body = resp.json()
    assert body["http"]["total_requests"] >= 2
    assert body["http"]["error_responses"] >= 1
    assert body["http"]["avg_latency_ms"] >= 0.0
    assert body["rag"]["verified"] == 1
    assert body["rag"]["insufficient_evidence"] == 1
