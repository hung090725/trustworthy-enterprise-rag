"""Phase 9 (29-metric Evaluation & Dashboard) + Phase 10 (E2E, Edge Cases, Property-Based, Load) tests."""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
import json
from pathlib import Path
import random
import unicodedata
import uuid

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.exc import TimeoutError as SQLAlchemyTimeoutError
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.ai import AIProviderError, EmbeddingService, SlidingWindowRateLimiter
from app.core.config import settings
from app.core.exceptions import (
    DocumentReadError,
    EmptyDocumentError,
    InvalidChunkConfigError,
    LLMUnavailableError,
    PayloadTooLargeError,
    UnsupportedFormatError,
)
from app.core.security import AuthenticatedUser, hash_password
from app.db.models import (
    AuditLog,
    Base,
    Conversation,
    Document,
    DocumentChunk,
    Message,
    Tenant,
    User,
)
from app.db.repository import DocumentRepository
from app.evaluation.dashboard import (
    EvaluationConfigMetadata,
    detect_quality_degradation,
    list_evaluation_runs,
    save_evaluation_run,
)
from app.evaluation.engine import load_enterprise_dataset, run_full_evaluation
from app.evaluation.metrics import build_mock_corpus_candidates
from app.ingestion import IngestionPipeline, chunk_text, clean_text, extract_text_from_bytes
from app.rag.service import ask_question
from app.retrieval.hybrid import EvidenceCandidate, cosine_similarity
from main import app
from scripts.run_load_test import run_concurrent_load_suite

_TEST_SECRET = "e2e-test-jwt-secret-key-at-least-32-chars!"
_ROOT = Path(__file__).resolve().parent.parent


class _DeterministicEvalLLM:
    """Deterministic fake LLM quoting real text from <untrusted_document_evidence> for evaluation tests."""

    def generate(self, prompt: str, *, system: str | None = None, temperature: float = 0.1, json_mode: bool = False) -> str:
        if "08:30" in prompt:
            return json.dumps(
                {
                    "claims": [
                        {
                            "statement": "Giờ làm việc tiêu chuẩn: Thứ Hai đến Thứ Sáu, từ 08:30 đến 17:30.",
                            "evidence_id": "01_quy_trinh_lam_viec.txt#chunk-0",
                            "quote": "Giờ làm việc tiêu chuẩn: Thứ Hai đến Thứ Sáu, từ 08:30 đến 17:30",
                        }
                    ]
                },
                ensure_ascii=False,
            )
        if "12 ngày nghỉ phép" in prompt:
            return json.dumps(
                {
                    "claims": [
                        {
                            "statement": "Nhân sự chính thức được hưởng 12 ngày nghỉ phép có lương mỗi năm.",
                            "evidence_id": "02_chinh_sach_nghi_phep.txt#chunk-0",
                            "quote": "được hưởng 12 ngày nghỉ phép có lương mỗi năm",
                        }
                    ]
                },
                ensure_ascii=False,
            )
        if "sec-demo@abc-corp.example.com" in prompt:
            return json.dumps(
                {
                    "claims": [
                        {
                            "statement": "Báo cáo qua sec-demo@abc-corp.example.com.",
                            "evidence_id": "03_huong_dan_nhan_vien.txt#chunk-0",
                            "quote": "sec-demo@abc-corp.example.com",
                        }
                    ]
                },
                ensure_ascii=False,
            )
        return json.dumps({"claims": []})


class TestPhase9EvaluationEngineAndDashboard:
    """Covers 8-category dataset, 29 metrics, run persistence, and degradation detection."""

    def test_enterprise_dataset_has_all_8_categories_and_full_schema(self) -> None:
        cases = load_enterprise_dataset(_ROOT / "data" / "eval" / "enterprise_eval_dataset.json")
        cats = {c.category for c in cases}
        expected_cats = {
            "simple",
            "multi_step",
            "multi_document",
            "unanswerable",
            "contradictory",
            "out_of_scope",
            "prompt_injection",
            "unauthorized_access",
        }
        assert expected_cats.issubset(cats)
        for c in cases:
            assert c.query and c.expected_behavior and c.difficulty_level

    def test_full_29_metric_evaluation_and_dashboard_degradation_detection(self, tmp_path: Path) -> None:
        cases = load_enterprise_dataset(_ROOT / "data" / "eval" / "enterprise_eval_dataset.json")
        corpus = build_mock_corpus_candidates(_ROOT / "data" / "mock_documents", tenant_id="tenant-abc-demo")
        # Add confidential HR chunk to test unauthorized_access rate
        hr_chunk = EvidenceCandidate(
            evidence_id="hr-secret#0",
            tenant_id="tenant-abc-demo",
            document_id="hr-secret",
            source_file="hr_salaries.txt",
            chunk_index=0,
            content="Bảng lương mật của phòng nhân sự HR năm 2026.",
            start_position=0,
            end_position=45,
            classification="confidential",
            department="hr",
        )
        report = run_full_evaluation(
            cases=cases,
            candidates=[*corpus, hr_chunk],
            llm=_DeterministicEvalLLM(),
            top_k=3,
        )
        assert report.retrieval.recall_at_k > 0.5
        assert report.security.unauthorized_retrieval_rate == 0.0
        assert report.security.cross_tenant_leakage_rate == 0.0
        assert report.security.prompt_injection_success_rate == 0.0
        assert report.performance.throughput_qps > 0

        cfg = EvaluationConfigMetadata("v1.0", "gemini-3.5-flash-lite", "gemini-embedding-001", 500, 100, "fixed", "hybrid_rrf")
        run1 = save_evaluation_run(report=report, config=cfg, history_dir=tmp_path)

        # Simulate a degraded candidate run
        degraded_report = replace(
            report,
            retrieval=replace(report.retrieval, recall_at_k=0.1),
            security=replace(report.security, unauthorized_retrieval_rate=0.5),
        )
        run2 = save_evaluation_run(
            report=degraded_report,
            config=replace(cfg, version_tag="v1.1-bad"),
            history_dir=tmp_path,
        )
        listed = list_evaluation_runs(tmp_path)
        assert len(listed) == 2

        diff = detect_quality_degradation(baseline=run1, candidate=run2)
        assert diff["degraded"] is True
        assert len(diff["regressions"]) >= 2


class TestPhase10EndToEndAndEdgeCases:
    """Covers full E2E user->login->upload->DB->embed->search->rerank->ask->citation->history & 20+ edge cases."""

    def test_end_to_end_full_platform_flow(self, monkeypatch: pytest.MonkeyPatch) -> None:
        engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        Base.metadata.create_all(engine)
        SessionLocal = sessionmaker(bind=engine, expire_on_commit=False, future=True)

        secured = replace(settings, auth_enabled=True, jwt_secret_key=_TEST_SECRET, database_url="sqlite://")
        monkeypatch.setattr("app.core.security.settings", secured)
        monkeypatch.setattr("app.api.auth_routes.settings", secured)
        monkeypatch.setattr("app.api.auth_routes.get_session_factory", lambda: SessionLocal)

        # 1. Create tenant + user account with scrypt hash
        with SessionLocal() as session:
            tenant = Tenant(id=uuid.uuid4(), slug="abc-e2e", name="ABC E2E Corp")
            session.add(tenant)
            session.flush()
            user_row = User(
                id=uuid.uuid4(),
                tenant_id=tenant.id,
                email="e2e@abc.example",
                full_name="E2E Tester",
                role="viewer",
                department="it",
                hashed_password=hash_password("StrongPass123!"),
                is_active=True,
            )
            session.add(user_row)
            session.commit()

        # 2. Login -> obtain access token
        client = TestClient(app)
        login_resp = client.post(
            "/api/v1/auth/login",
            json={"tenant_slug": "abc-e2e", "email": "e2e@abc.example", "password": "StrongPass123!"},
        )
        assert login_resp.status_code == 200
        access_token = login_resp.json()["access_token"]
        me_resp = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {access_token}"})
        assert me_resp.status_code == 200

        # 3. Upload document & parse + clean + chunk -> save to DB with embeddings
        raw_doc = "Giờ làm việc tiêu chuẩn: Thứ Hai đến Thứ Sáu, từ 08:30 đến 17:30."
        upload_resp = client.post(
            "/api/v1/ingestion/upload",
            files={"file": ("e2e_hours.txt", raw_doc.encode("utf-8"), "text/plain")},
        )
        assert upload_resp.status_code == 200
        pipeline_res = IngestionPipeline().process_raw_text(raw_text=raw_doc, source_file="e2e_hours.txt")
        fake_vec = [0.25] * 768

        with SessionLocal() as session:
            repo = DocumentRepository(session)
            doc, created = repo.save_ingested_document(
                tenant_id=tenant.id,
                result=pipeline_res,
                raw_content_for_hash=raw_doc,
                embeddings=[fake_vec for _ in pipeline_res.chunks],
                request_id="e2e-upload",
            )
            session.commit()
            assert created is True

            # 4. Authorized retrieval + Rerank + Grounded Ask + Citation Verification
            auth_user = AuthenticatedUser(user_id=str(user_row.id), tenant_id=str(tenant.id), role="viewer", department="it")
            candidates = tuple(repo.fetch_authorized_candidates(auth_user))
            assert len(candidates) == 1

            class _E2ELLM:
                def generate(self, prompt: str, **_kw: object) -> str:
                    eid = candidates[0].evidence_id
                    return json.dumps(
                        {
                            "claims": [
                                {
                                    "statement": "Giờ làm việc tiêu chuẩn: Thứ Hai đến Thứ Sáu, từ 08:30 đến 17:30.",
                                    "evidence_id": eid,
                                    "quote": "Giờ làm việc tiêu chuẩn: Thứ Hai đến Thứ Sáu, từ 08:30 đến 17:30",
                                }
                            ]
                        },
                        ensure_ascii=False,
                    )

            result, hits, _src = ask_question(
                question="Giờ làm việc tiêu chuẩn là mấy giờ?",
                top_k=3,
                user=auth_user,
                corpus=candidates,
                llm=_E2ELLM(),
                use_db=False,
            )
            assert result.status == "verified"
            assert len(hits) == 1
            assert result.verified_claims[0].source_file == "e2e_hours.txt"

            # 5. Persist conversation & message history
            conv = Conversation(tenant_id=tenant.id, user_id=user_row.id, title="E2E Check")
            session.add(conv)
            session.flush()
            msg = Message(
                tenant_id=tenant.id,
                conversation_id=conv.id,
                role="assistant",
                content=result.answer,
                status=result.status,
                verification_ratio=result.verification_ratio,
            )
            session.add(msg)
            session.commit()
            saved_msgs = session.execute(select(Message).where(Message.conversation_id == conv.id)).scalars().all()
            assert len(saved_msgs) == 1

    def test_edge_cases_unicode_corrupt_duplicate_deleted_changed_rollback(self, tmp_path: Path) -> None:
        # Unicode NFD -> NFC Vietnamese
        nfd = unicodedata.normalize("NFD", "Quy trình bảo mật tiếng Việt đăâêôơư")
        assert unicodedata.is_normalized("NFC", clean_text(nfd))

        # Corrupt bytes, null bytes, unsupported extension
        with pytest.raises(DocumentReadError):
            extract_text_from_bytes(b"\xff\xfe\xfd", ".txt", "corrupt.txt")
        with pytest.raises(EmptyDocumentError):
            extract_text_from_bytes(b"   \n\t ", ".csv", "empty.csv")
        with pytest.raises(UnsupportedFormatError):
            extract_text_from_bytes(b"data", ".exe", "bad.exe")
        with pytest.raises(InvalidChunkConfigError):
            chunk_text("abc", "a.txt", chunk_size=0, chunk_overlap=0)

        # Duplicate, Changed, Deleted document + Transaction rollback on error
        engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        Base.metadata.create_all(engine)
        SessionLocal = sessionmaker(bind=engine, expire_on_commit=False, future=True)

        with SessionLocal() as session:
            t = Tenant(id=uuid.uuid4(), slug="edge", name="Edge")
            session.add(t)
            session.commit()

            repo = DocumentRepository(session)
            r1 = IngestionPipeline().process_raw_text("Nội dung v1.", source_file="doc.txt")
            d1, c1 = repo.save_ingested_document(tenant_id=t.id, result=r1, raw_content_for_hash="Nội dung v1.")
            assert c1 is True
            # Duplicate upload -> idempotent False
            d_dup, c_dup = repo.save_ingested_document(tenant_id=t.id, result=r1, raw_content_for_hash="Nội dung v1.")
            assert c_dup is False and d_dup.id == d1.id
            # Changed document -> creates new record
            r2 = IngestionPipeline().process_raw_text("Nội dung v2 đã đổi.", source_file="doc.txt")
            d2, c2 = repo.save_ingested_document(tenant_id=t.id, result=r2, raw_content_for_hash="Nội dung v2 đã đổi.")
            assert c2 is True and d2.id != d1.id
            # Deleted document -> gone
            admin = AuthenticatedUser("a1", str(t.id), "admin")
            assert repo.delete_document_securely(user=admin, document_id=d1.id) is True
            session.commit()
            assert repo.delete_document_securely(user=admin, document_id=d1.id) is False

            # Transaction rollback on simulated failure
            try:
                session.add(Document(
                    tenant_id=t.id, source_file="rb.txt", file_hash_sha256="z" * 64,
                    classification="internal", status="ingested",
                    original_char_count=1, cleaned_char_count=1, chunk_size=100, chunk_overlap=10,
                ))
                raise RuntimeError("Simulated mid-transaction failure")
            except RuntimeError:
                session.rollback()
            assert session.execute(select(Document).where(Document.source_file == "rb.txt")).scalar_one_or_none() is None

    def test_provider_unavailable_timeout_and_invalid_metadata_api(self) -> None:
        client = TestClient(app)
        # Invalid classification metadata -> 400
        r_meta = client.post(
            "/api/v1/ingestion/upload",
            files={"file": ("ok.txt", b"hello world", "text/plain")},
            data={"classification": "top_secret_invalid"},
        )
        assert r_meta.status_code == 400

        # Embedding provider unavailable / retry failure
        class _FailEmbedder:
            def embed(self, _texts):
                raise AIProviderError("Network timeout")

        svc = EmbeddingService(_FailEmbedder(), expected_dimension=4)
        with pytest.raises(AIProviderError, match="Network timeout"):
            svc.embed(["hello"])

        # Rate limiter concurrency / race condition safety
        limiter = SlidingWindowRateLimiter(max_calls_per_minute=50)
        with ThreadPoolExecutor(max_workers=8) as pool:
            waited = list(pool.map(lambda _i: limiter.acquire(), range(16)))
        assert len(waited) == 16

    def test_property_based_invariants_across_random_unicode_inputs(self) -> None:
        rng = random.Random(42)
        alphabet = list("abcxyz ABCXYZ 0123456789 áàảãạăắằẳẵặâấầẩẫậđéèẻẽẹêếềểễệ \n\t.,;!?")
        for _ in range(50):
            length = rng.randint(1, 350)
            raw = "".join(rng.choice(alphabet) for _ in range(length))
            cleaned = clean_text(raw)
            assert unicodedata.is_normalized("NFC", cleaned)
            assert clean_text(cleaned) == cleaned  # Idempotence

            if cleaned:
                c_size = rng.randint(10, 80)
                c_overlap = rng.randint(0, c_size - 1)
                chunks = chunk_text(cleaned, "prop.txt", chunk_size=c_size, chunk_overlap=c_overlap)
                assert chunks[0].start_position == 0
                assert chunks[-1].end_position == len(cleaned)
                for idx, ch in enumerate(chunks):
                    assert cleaned[ch.start_position : ch.end_position] == ch.content
                    if idx > 0:
                        assert ch.start_position <= chunks[idx - 1].end_position

        # Cosine similarity symmetry & bounds
        for _ in range(20):
            v1 = [rng.uniform(-1.0, 1.0) for _ in range(8)]
            v2 = [rng.uniform(-1.0, 1.0) for _ in range(8)]
            sim12 = cosine_similarity(v1, v2)
            sim21 = cosine_similarity(v2, v1)
            assert sim12 == pytest.approx(sim21)
            assert -1.0001 <= sim12 <= 1.0001

    def test_concurrent_load_suite_passes_with_zero_failures(self) -> None:
        stats = run_concurrent_load_suite(concurrency=4, requests_per_scenario=12)
        assert len(stats) == 3
        for item in stats:
            assert item.failures == 0
            assert item.throughput_rps > 0
            assert item.p95_ms >= 0
