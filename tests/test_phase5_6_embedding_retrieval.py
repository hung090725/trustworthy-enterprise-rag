"""Phase 5 (Embedding Engineering) & Phase 6 (Enterprise Retrieval Engine) tests."""

import uuid

import httpx
import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.ai import (
    AIProviderError,
    EmbeddingService,
    OllamaClient,
    OllamaClientError,
    SlidingWindowRateLimiter,
    reembed_tenant_chunks,
)
from app.core.security import AuthenticatedUser
from app.db.models import Base, ChunkEmbedding, Document, DocumentChunk, Tenant
from app.evaluation.metrics import ndcg_at_k, precision_at_k
from app.retrieval.hybrid import (
    EvidenceCandidate,
    build_pgvector_hybrid_sql,
    lexical_overlap_score,
    retrieve_authorized_hybrid,
    strip_vietnamese_accents,
)


class _FakeEmbedder:
    def __init__(self, dim: int = 4, fail: bool = False) -> None:
        self.dim = dim
        self.fail = fail
        self.calls: list[list[str]] = []

    def embed(self, texts):
        if self.fail:
            raise AIProviderError("Provider unavailable")
        batch = list(texts)
        self.calls.append(batch)
        return [[float(idx + 1)] + [0.1] * (self.dim - 1) for idx, _ in enumerate(batch)]


class TestPhase5EmbeddingEngineering:
    """Tests for EmbeddingService, OllamaClient retry/timeout, and re-embedding."""

    def test_batch_processing_cache_and_cost_telemetry(self) -> None:
        fake = _FakeEmbedder(dim=4)
        svc = EmbeddingService(
            fake,
            model_name="gemini-embedding-001",
            model_version="v1",
            expected_dimension=4,
            batch_size=2,
            cost_per_1m_tokens_usd=0.10,
        )
        res1 = svc.embed_with_metadata(["alpha text", "beta text", "gamma text"])
        assert len(res1.vectors) == 3
        assert len(fake.calls) == 2  # 3 items split into batches of [2, 1]
        assert res1.cache_hits == 0
        assert res1.cache_misses == 3
        assert res1.estimated_tokens > 0
        assert res1.estimated_cost_usd > 0

        # Repeat 2 cached + 1 new -> provider only called once with ["delta text"]
        res2 = svc.embed_with_metadata(["alpha text", "beta text", "delta text"])
        assert len(res2.vectors) == 3
        assert res2.cache_hits == 2
        assert res2.cache_misses == 1
        assert fake.calls[-1] == ["delta text"]

        stats = svc.get_stats()
        assert stats.total_requests == 2
        assert stats.cache_hits == 2
        assert stats.cache_misses == 4

    def test_dimension_mismatch_and_quota_guard_and_provider_unavailable(self) -> None:
        bad_dim = _FakeEmbedder(dim=3)
        svc = EmbeddingService(bad_dim, expected_dimension=4)
        with pytest.raises(AIProviderError, match="dimension mismatch"):
            svc.embed(["hello"])

        quota_svc = EmbeddingService(_FakeEmbedder(dim=4), expected_dimension=4, max_tokens_per_call=2)
        with pytest.raises(AIProviderError, match="cost/quota guard"):
            quota_svc.embed(["this text definitely exceeds two tokens"])

        down_svc = EmbeddingService(_FakeEmbedder(dim=4, fail=True), expected_dimension=4)
        with pytest.raises(AIProviderError, match="Provider unavailable"):
            down_svc.embed(["hello"])

    def test_rate_limiter_waits_when_rpm_exceeded(self) -> None:
        slept: list[float] = []
        now = [100.0]

        def clock() -> float:
            return now[0]

        def sleeper(sec: float) -> None:
            slept.append(sec)
            now[0] += sec

        limiter = SlidingWindowRateLimiter(max_calls_per_minute=2, clock_fn=clock, sleep_fn=sleeper)
        assert limiter.acquire() == 0.0
        assert limiter.acquire() == 0.0
        waited = limiter.acquire()
        assert waited == pytest.approx(60.0)
        assert slept == [pytest.approx(60.0)]

    def test_ollama_client_retries_on_503_then_succeeds(self) -> None:
        attempts = {"count": 0}

        def handler(request: httpx.Request) -> httpx.Response:
            attempts["count"] += 1
            if attempts["count"] == 1:
                return httpx.Response(503, json={"error": "loading"})
            return httpx.Response(200, json={"embeddings": [[0.1, 0.2, 0.3, 0.4]]})

        client = httpx.Client(transport=httpx.MockTransport(handler))
        ollama = OllamaClient(
            expected_dimension=4,
            max_retries=2,
            retry_base_delay=0.0,
            http_client=client,
            sleep_fn=lambda _s: None,
        )
        vecs = ollama.embed(["xin chào"])
        assert attempts["count"] == 2
        assert len(vecs) == 1 and len(vecs[0]) == 4

    def test_ollama_client_raises_on_persistent_error(self) -> None:
        def handler(_request: httpx.Request) -> httpx.Response:
            return httpx.Response(503, json={"error": "down"})

        client = httpx.Client(transport=httpx.MockTransport(handler))
        ollama = OllamaClient(
            expected_dimension=4,
            max_retries=1,
            retry_base_delay=0.0,
            http_client=client,
            sleep_fn=lambda _s: None,
        )
        with pytest.raises(OllamaClientError):
            ollama.embed(["xin chào"])

    def test_reembed_tenant_chunks_preserves_history_and_updates_active_version(self) -> None:
        engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(engine)
        SessionLocal = sessionmaker(bind=engine, future=True)

        with SessionLocal() as session:
            tenant = Tenant(id=uuid.uuid4(), slug="abc-corp", name="ABC Corp")
            session.add(tenant)
            session.flush()

            doc = Document(
                tenant_id=tenant.id,
                source_file="policy.txt",
                file_hash_sha256="a" * 64,
                classification="internal",
                status="indexed",
                original_char_count=20,
                cleaned_char_count=20,
                chunk_size=500,
                chunk_overlap=50,
            )
            session.add(doc)
            session.flush()

            chunk = DocumentChunk(
                tenant_id=tenant.id,
                document_id=doc.id,
                chunk_index=0,
                content="Chính sách bảo mật ABC",
                start_position=0,
                end_position=22,
                content_sha256="b" * 64,
                embedding=[0.5] * 4,
            )
            session.add(chunk)
            session.flush()

            old_emb = ChunkEmbedding(
                tenant_id=tenant.id,
                chunk_id=chunk.id,
                model_name="old-model",
                model_version="v1",
                dimension=4,
                vector_status="ready",
                embedding=[0.5] * 4,
                is_active=True,
            )
            session.add(old_emb)
            session.commit()

            svc_v2 = EmbeddingService(
                _FakeEmbedder(dim=4),
                model_name="gemini-embedding-001",
                model_version="v2",
                expected_dimension=4,
            )
            report = reembed_tenant_chunks(session, tenant_id=tenant.id, embedding_service=svc_v2)
            session.commit()

            assert report.chunks_reembedded == 1
            assert report.deactivated_previous_embeddings == 1
            rows = session.execute(select(ChunkEmbedding).order_by(ChunkEmbedding.model_version)).scalars().all()
            assert len(rows) == 2
            v1_row = next(r for r in rows if r.model_version == "v1")
            v2_row = next(r for r in rows if r.model_version == "v2")
            assert v1_row.is_active is False
            assert v2_row.is_active is True
            assert v2_row.model_name == "gemini-embedding-001"


class TestPhase6EnterpriseRetrieval:
    """Tests for Vietnamese accent folding, metadata filters, FTS SQL, metrics, and Retrieval Security."""

    def test_vietnamese_accent_folding_recovers_unaccented_queries(self) -> None:
        assert strip_vietnamese_accents("Đào tạo Bảo mật Dữ liệu") == "dao tao bao mat du lieu"
        doc = "Nhân viên chính thức được hưởng 12 ngày nghỉ phép năm."
        exact_score = lexical_overlap_score("nghỉ phép năm", doc)
        folded_score = lexical_overlap_score("nghi phep nam", doc)
        assert folded_score > 0.7
        assert exact_score > folded_score

    def test_metadata_filtering_and_retrieval_security_before_ranking(self) -> None:
        hr_secret = EvidenceCandidate(
            evidence_id="hr-1",
            tenant_id="tenant-abc",
            document_id="doc-hr",
            source_file="hr_salaries.txt",
            chunk_index=0,
            content="Bảng lương thưởng bí mật phòng nhân sự HR 2026.",
            start_position=0,
            end_position=46,
            classification="confidential",
            department="hr",
            embedding=(1.0, 0.0, 0.0, 0.0),
            grants=(("department", "hr", "read"),),
        )
        sales_doc = EvidenceCandidate(
            evidence_id="sales-1",
            tenant_id="tenant-abc",
            document_id="doc-sales",
            source_file="sales_guide.txt",
            chunk_index=0,
            content="Quy trình bán hàng phòng kinh doanh Sales 2026.",
            start_position=0,
            end_position=47,
            classification="internal",
            department="sales",
            embedding=(0.8, 0.2, 0.0, 0.0),
        )
        other_tenant_doc = EvidenceCandidate(
            evidence_id="other-1",
            tenant_id="tenant-other",
            document_id="doc-other",
            source_file="other.txt",
            chunk_index=0,
            content="Bảng lương thưởng bí mật phòng nhân sự HR 2026.",
            start_position=0,
            end_position=46,
            classification="public",
            department=None,
            embedding=(1.0, 0.0, 0.0, 0.0),
        )

        sales_user = AuthenticatedUser(
            user_id="u-sales", tenant_id="tenant-abc", role="viewer", department="sales"
        )
        hr_user = AuthenticatedUser(
            user_id="u-hr", tenant_id="tenant-abc", role="viewer", department="hr"
        )

        # Sales user queries exact HR confidential keywords -> MUST get 0 HR chunks
        sales_hits = retrieve_authorized_hybrid(
            user=sales_user,
            query="Bảng lương thưởng bí mật phòng nhân sự HR",
            candidates=[hr_secret, sales_doc, other_tenant_doc],
            query_embedding=(1.0, 0.0, 0.0, 0.0),
            top_k=5,
            min_lexical_score=0.2,
            min_vector_score=0.5,
        )
        assert all(h.candidate.department != "hr" for h in sales_hits)
        assert all(h.candidate.tenant_id == "tenant-abc" for h in sales_hits)

        # HR user with department_filter='hr' gets HR secret
        hr_hits = retrieve_authorized_hybrid(
            user=hr_user,
            query="Bảng lương phòng nhân sự HR",
            candidates=[hr_secret, sales_doc, other_tenant_doc],
            query_embedding=(1.0, 0.0, 0.0, 0.0),
            top_k=5,
            department_filter="hr",
        )
        assert len(hr_hits) == 1
        assert hr_hits[0].candidate.evidence_id == "hr-1"

    def test_precision_at_k_and_ndcg_at_k_metrics(self) -> None:
        retrieved = ["a.txt", "b.txt", "a.txt"]
        assert precision_at_k(retrieved, ["a.txt"], k=3) == pytest.approx(2 / 3)
        assert ndcg_at_k(["a.txt", "b.txt", "c.txt"], ["a.txt"], k=3) == pytest.approx(1.0)
        assert ndcg_at_k(["b.txt", "a.txt", "c.txt"], ["a.txt"], k=3) < 1.0

    def test_pgvector_hybrid_sql_includes_fts_tsvector_and_security_filters(self) -> None:
        sql = build_pgvector_hybrid_sql()
        assert "to_tsvector('simple', coalesce(dc.content, ''))" in sql
        assert "plainto_tsquery('simple', :query_text)" in sql
        assert "ts_rank_cd" in sql
        assert "similarity(dc.content, :query_text)" in sql
        assert "d.id = ANY(:allowed_document_ids)" in sql
        assert ":classification_filter" in sql
        assert ":department_filter" in sql
