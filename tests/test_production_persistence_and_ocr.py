"""Tests for DB-backed Auth stores, Chat/Feedback persistence, Background Upload, OCR, and Semantic Reranker."""

from dataclasses import replace
import io
import time
import uuid

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core import security as sec_mod
from app.core.config import settings
from app.core.exceptions import AuthenticationError, EmptyDocumentError
from app.core.mailer import send_password_reset_email
from app.db import session as db_session
from app.db.models import Base, Permission, Role, RolePermission, Tenant, User, UserRole
from app.ingestion.loader import extract_text_from_bytes
from app.rag.evidence_first import CitationVerification, EvidenceFirstResult
from app.rag.history import list_chat_history, save_message_feedback, save_rag_interaction
from app.retrieval.hybrid import EvidenceCandidate, RetrievedEvidence
from app.retrieval.reranker import SemanticCrossReranker
from main import create_app


def test_db_backed_session_lockout_and_rate_limiter_survive_memory_clear(monkeypatch: pytest.MonkeyPatch) -> None:
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        future=True,
    )
    SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    with SessionLocal() as s:
        s.execute(text("CREATE TABLE auth_sessions (session_id VARCHAR(64) PRIMARY KEY, user_id VARCHAR(64), tenant_id VARCHAR(64), role VARCHAR(64), jti VARCHAR(64), issued_at INTEGER, expires_at INTEGER)"))
        s.execute(text("CREATE TABLE auth_login_attempts (subject_key VARCHAR(255) PRIMARY KEY, failure_count INTEGER, window_started_at REAL, locked_until REAL)"))
        s.execute(text("CREATE TABLE api_rate_limits (rate_key VARCHAR(255) PRIMARY KEY, hit_count INTEGER, window_started_at REAL)"))
        s.execute(text("CREATE TABLE revoked_tokens (jti VARCHAR(64) PRIMARY KEY, expires_at INTEGER)"))
        s.commit()

    monkeypatch.setattr(sec_mod, "settings", replace(settings, database_url="sqlite+pysqlite:///:memory:"))
    monkeypatch.setattr(db_session, "get_session_factory", lambda: SessionLocal)

    reg = sec_mod.SessionRegistry()
    u = sec_mod.AuthenticatedUser(user_id="u1", tenant_id="t1", role="viewer", jti="jti-1", exp=int(time.time()) + 3600)
    reg.register(u)
    reg._sessions.clear()  # simulate worker restart
    assert len(reg.list_for_user("u1", "t1")) == 1

    guard = sec_mod.LoginProtectionGuard(max_attempts=2, window_seconds=300, lockout_seconds=300)
    guard.record_failure("ip:t:a@b.com")
    guard.record_failure("ip:t:a@b.com")
    guard.clear()
    with pytest.raises(AuthenticationError):
        guard.check_allowed("ip:t:a@b.com")

    rl = sec_mod.ApiRateLimiter(max_requests=2, window_seconds=60)
    assert rl.allow("k1") is True
    assert rl.allow("k1") is True
    rl.clear()
    assert rl.allow("k1") is False
    engine.dispose()


def test_dynamic_rbac_permissions_and_smtp_mailer(monkeypatch: pytest.MonkeyPatch) -> None:
    engine = create_engine("sqlite+pysqlite:///:memory:", future=True)
    Base.metadata.create_all(engine)
    SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)

    tid, uid, rid, pid = uuid.uuid4(), uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    with SessionLocal() as s:
        s.add(Tenant(id=tid, slug="rbac-corp", name="RBAC Corp"))
        s.add(User(id=uid, tenant_id=tid, email="u@rbac.com", full_name="U", role="viewer", hashed_password="h"))
        s.add(Role(id=rid, tenant_id=tid, name="custom_auditor"))
        s.add(Permission(id=pid, code="audit:export"))
        s.flush()
        s.add(UserRole(tenant_id=tid, user_id=uid, role_id=rid))
        s.add(RolePermission(tenant_id=tid, role_id=rid, permission_id=pid))
        s.commit()

        perms = sec_mod.resolve_user_permissions(
            s,
            sec_mod.AuthenticatedUser(user_id=str(uid), tenant_id=str(tid), role="viewer"),
        )
        assert "audit:export" in perms
    engine.dispose()

    monkeypatch.delenv("SMTP_HOST", raising=False)
    assert send_password_reset_email(to_email="a@b.com", reset_token="tok", tenant_slug="abc") == "smtp_not_configured"


def test_chat_history_citations_and_feedback_persisted_in_db() -> None:
    engine = create_engine("sqlite+pysqlite:///:memory:", future=True)
    Base.metadata.create_all(engine)
    SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)

    tid = uuid.uuid4()
    with SessionLocal() as s:
        s.add(Tenant(id=tid, slug="chat-corp", name="Chat Corp"))
        s.commit()

        user = sec_mod.AuthenticatedUser(user_id="demo-viewer", tenant_id=str(tid), role="viewer")
        res = EvidenceFirstResult(
            question="Nghỉ phép năm?",
            status="verified",
            answer="12 ngày phép.",
            verification_ratio=1.0,
            verified_claims=(
                CitationVerification(
                    statement="12 ngày phép.",
                    evidence_id="e1",
                    quote="12 ngày phép",
                    verified=True,
                    reason="verified_exact_substring",
                    source_file="hr.txt",
                    chunk_index=0,
                ),
            ),
            rejected_claims=(),
        )
        conv_id, msg_id = save_rag_interaction(s, user=user, question="Nghỉ phép năm?", result=res)
        assert conv_id and msg_id

        history = list_chat_history(s, user=user, limit=5)
        assert len(history) == 1
        assert history[0]["question"] == "Nghỉ phép năm?"

        fb_id = save_message_feedback(s, user=user, message_id=msg_id, rating=1, comment="Chuẩn")
        assert fb_id
    engine.dispose()


def test_background_upload_and_pdf_ocr_and_semantic_reranker() -> None:
    client = TestClient(create_app())
    up = client.post(
        "/api/v1/ingestion/upload",
        files={"file": ("bg.txt", io.BytesIO(b"Noi dung tai lieu chay nen."), "text/plain")},
        data={"background": "true"},
    )
    assert up.status_code == 200
    job_id = up.json()["job_id"]
    assert job_id

    for _ in range(20):
        st = client.get(f"/api/v1/ingestion/jobs/{job_id}")
        assert st.status_code == 200
        if st.json()["state"] == "completed":
            break
        time.sleep(0.05)
    assert st.json()["state"] == "completed"
    assert st.json()["total_chunks"] == 1

    # PDF with no text layer: raises EmptyDocumentError without OCR, extracts text with OCR hook
    minimal_blank_pdf = b"%PDF-1.4\n1 0 obj<< /Type /Catalog /Pages 2 0 R >>endobj\n2 0 obj<< /Type /Pages /Kids [3 0 R] /Count 1 >>endobj\n3 0 obj<< /Type /Page /Parent 2 0 R /MediaBox [0 0 100 100] >>endobj\nxref\n0 4\n0000000000 65535 f \n0000000009 00000 n \n0000000058 00000 n \n0000000115 00000 n \ntrailer<< /Size 4 /Root 1 0 R >>\nstartxref\n190\n%%EOF"
    with pytest.raises(EmptyDocumentError):
        extract_text_from_bytes(minimal_blank_pdf, ".pdf", "scan.pdf", enable_ocr=False)

    ocr_text = extract_text_from_bytes(
        minimal_blank_pdf,
        ".pdf",
        "scan.pdf",
        enable_ocr=True,
        ocr_fn=lambda _b, _f: "Van ban OCR tu PDF scan.",
    )
    assert "Van ban OCR" in ocr_text

    # SemanticCrossReranker ranks by cosine similarity + falls back cleanly
    class _Emb:
        def embed(self, texts):
            return [[1.0, 0.0] if "chính xác" in t else [0.0, 1.0] for t in texts]

    c1 = EvidenceCandidate("e1", "t1", "d1", "a.txt", 0, "nội dung khác", 0, 10)
    c2 = EvidenceCandidate("e2", "t1", "d2", "b.txt", 0, "nội dung chính xác", 0, 10)
    hits = [
        RetrievedEvidence(c1, 0.5, 0.5, 0.02, 1),
        RetrievedEvidence(c2, 0.5, 0.5, 0.02, 2),
    ]
    reranked = SemanticCrossReranker(embedder=_Emb()).rerank("chính xác", hits, top_k=2)
    assert reranked[0].candidate.evidence_id == "e2"


def test_rasterized_pil_scanned_pdf_triggers_ocr_path() -> None:
    from PIL import Image, ImageDraw

    img = Image.new("RGB", (400, 120), "white")
    ImageDraw.Draw(img).text((20, 40), "SCAN TEST 2026", fill="black")
    buf = io.BytesIO()
    img.save(buf, format="PDF")
    pdf_bytes = buf.getvalue()

    with pytest.raises(EmptyDocumentError):
        extract_text_from_bytes(pdf_bytes, ".pdf", "pil_scan.pdf", enable_ocr=False)

    extracted = extract_text_from_bytes(
        pdf_bytes,
        ".pdf",
        "pil_scan.pdf",
        enable_ocr=True,
        ocr_fn=lambda _b, _f: "SCAN TEST 2026",
    )
    assert extracted == "SCAN TEST 2026"


def test_semantic_chunking_and_db_password_reset_and_tooltip_delay(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.ingestion.chunker import chunk_structured_document

    doc_text = (
        "Chính sách nghỉ phép năm cho nhân viên chính thức là 12 ngày mỗi năm. "
        "Nhân viên thử việc chưa được hưởng phép năm có lương. "
        "Quy định bảo mật yêu cầu bật MFA và đổi mật khẩu định kỳ 90 ngày."
    )
    chunks = chunk_structured_document(
        text=doc_text,
        source_file="semantic.txt",
        chunk_size=130,
        chunk_overlap=20,
        strategy="semantic",
    )
    assert len(chunks) >= 2
    assert all(doc_text[c.start_position:c.end_position] == c.content for c in chunks)

    # DB-backed PasswordResetStore survives memory clear()
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        future=True,
    )
    SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    with SessionLocal() as s:
        s.execute(
            text(
                "CREATE TABLE password_reset_tokens ("
                "token_digest VARCHAR(64) PRIMARY KEY, user_id VARCHAR(64), "
                "tenant_id VARCHAR(64), expires_at INTEGER, used BOOLEAN)"
            )
        )
        s.commit()

    monkeypatch.setattr(sec_mod, "settings", replace(settings, database_url="sqlite+pysqlite:///:memory:"))
    monkeypatch.setattr(db_session, "get_session_factory", lambda: SessionLocal)

    prs = sec_mod.PasswordResetStore()
    raw = prs.create_token("u-reset", "t-reset")
    prs.clear()
    uid, tid = prs.consume_token(raw)
    assert (uid, tid) == ("u-reset", "t-reset")
    with pytest.raises(AuthenticationError):
        prs.consume_token(raw)
    engine.dispose()

    # Tooltip dwell delay check
    js = TestClient(create_app()).get("/static/app.js").text
    assert "HOVER_DELAY_MS = 550" in js
