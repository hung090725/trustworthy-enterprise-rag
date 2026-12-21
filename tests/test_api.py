"""Integration tests for FastAPI Document Ingestion endpoints."""

from dataclasses import replace
from pathlib import Path
from fastapi.testclient import TestClient
import pytest

from app.api import routes as api_routes
from app.core.config import _validate_settings, settings
from main import app, create_app

client = TestClient(app)


def test_health_endpoint() -> None:
    response = client.get("/health")

    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert data["module"] == "Document Ingestion & Chunking"


def test_demo_ui_root_returns_html() -> None:
    response = client.get("/")

    assert response.status_code == 200
    assert "text/html" in response.headers["content-type"]
    assert "Trustworthy Enterprise RAG Platform" in response.text


def test_list_mock_documents_returns_five_abc_files() -> None:
    response = client.get("/api/v1/ingestion/documents")

    assert response.status_code == 200
    docs = response.json()["documents"]
    assert len(docs) >= 5
    assert "01_quy_trinh_lam_viec.txt" in docs
    assert "05_huong_dan_su_dung_he_thong.txt" in docs


def test_ingest_mock_file_success() -> None:
    response = client.post(
        "/api/v1/ingestion/file",
        json={
            "file_path": "01_quy_trinh_lam_viec.txt",
            "chunk_size": 300,
            "chunk_overlap": 60,
        },
    )

    assert response.status_code == 200
    body = response.json()
    assert body["source_file"] == "01_quy_trinh_lam_viec.txt"
    assert body["total_chunks"] >= 2
    assert body["chunk_size"] == 300
    assert body["chunk_overlap"] == 60
    assert body["chunks"][0]["chunk_index"] == 0
    assert body["chunks"][0]["start_position"] == 0
    assert "ABC Corporation" in body["chunks"][0]["content"]


def test_ingest_missing_file_returns_404() -> None:
    response = client.post(
        "/api/v1/ingestion/file",
        json={"file_path": "khong_ton_tai_999.txt"},
    )

    assert response.status_code == 404
    body = response.json()
    assert body["error_code"] == "DOCUMENT_NOT_FOUND"


def test_ingest_path_traversal_returns_403() -> None:
    response = client.post(
        "/api/v1/ingestion/file",
        json={"file_path": "../../.env.example"},
    )

    assert response.status_code == 403
    body = response.json()
    assert body["error_code"] == "ACCESS_DENIED_PATH"


def test_ingest_empty_file_in_temp_data_dir_returns_400(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    empty_file = tmp_path / "empty_doc.txt"
    empty_file.write_text("   \n  ", encoding="utf-8")
    monkeypatch.setattr(api_routes, "settings", replace(settings, data_dir=tmp_path))

    response = client.post(
        "/api/v1/ingestion/file",
        json={"file_path": "empty_doc.txt"},
    )

    assert response.status_code == 400
    assert response.json()["error_code"] == "EMPTY_DOCUMENT"


def test_ingest_invalid_chunk_config_returns_422() -> None:
    response = client.post(
        "/api/v1/ingestion/file",
        json={
            "file_path": "01_quy_trinh_lam_viec.txt",
            "chunk_size": 100,
            "chunk_overlap": 120,
        },
    )

    assert response.status_code == 422
    assert response.json()["error_code"] == "INVALID_CHUNK_CONFIG"


def test_upload_valid_txt_and_reject_unsupported_format() -> None:
    txt_content = "Tài liệu thử nghiệm tiếng Việt.\n\n   Nội dung cần làm sạch và chia đoạn."
    ok_resp = client.post(
        "/api/v1/ingestion/upload",
        files={"file": ("sample.txt", txt_content.encode("utf-8"), "text/plain")},
        data={"chunk_size": "40", "chunk_overlap": "10"},
    )

    assert ok_resp.status_code == 200
    ok_data = ok_resp.json()
    assert ok_data["source_file"] == "sample.txt"
    assert ok_data["total_chunks"] >= 2

    bad_resp = client.post(
        "/api/v1/ingestion/upload",
        files={"file": ("sample.pdf", b"%PDF-1.4", "application/pdf")},
    )
    assert bad_resp.status_code == 415
    assert bad_resp.json()["error_code"] == "UNSUPPORTED_FORMAT"


def test_ingest_raw_text_endpoint() -> None:
    ok_resp = client.post(
        "/api/v1/ingestion/text",
        json={
            "source_file": "inline_policy.txt",
            "content": "  Chính sách bảo mật\r\n\r\n\r\nKhông chia sẻ API Key.  ",
            "chunk_size": 200,
            "chunk_overlap": 20,
        },
    )
    assert ok_resp.status_code == 200
    assert ok_resp.json()["chunks"][0]["content"] == "Chính sách bảo mật\n\nKhông chia sẻ API Key."

    empty_resp = client.post(
        "/api/v1/ingestion/text",
        json={"source_file": "inline_empty.txt", "content": "   \n\t  "},
    )
    assert empty_resp.status_code == 400
    assert empty_resp.json()["error_code"] == "EMPTY_DOCUMENT"


def test_upload_rejects_oversized_file_with_413(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(api_routes, "settings", replace(settings, max_file_size_bytes=50))
    oversized = ("ABC " * 30).encode("utf-8")

    response = client.post(
        "/api/v1/ingestion/upload",
        files={"file": ("big.txt", oversized, "text/plain")},
    )

    assert response.status_code == 413
    assert response.json()["error_code"] == "PAYLOAD_TOO_LARGE"


def test_upload_rejects_empty_and_whitespace_only_files() -> None:
    empty_resp = client.post(
        "/api/v1/ingestion/upload",
        files={"file": ("empty.txt", b"", "text/plain")},
    )
    assert empty_resp.status_code == 400
    assert empty_resp.json()["error_code"] == "EMPTY_DOCUMENT"

    ws_resp = client.post(
        "/api/v1/ingestion/upload",
        files={"file": ("ws.txt", b"   \r\n\t  ", "text/plain")},
    )
    assert ws_resp.status_code == 400
    assert ws_resp.json()["error_code"] == "EMPTY_DOCUMENT"


def test_upload_rejects_invalid_utf8_without_leaking_codec_details() -> None:
    response = client.post(
        "/api/v1/ingestion/upload",
        files={"file": ("bad_utf8.txt", b"\xff\xfe\xfa", "text/plain")},
    )

    assert response.status_code == 400
    body = response.json()
    assert body["error_code"] == "DOCUMENT_READ_ERROR"
    assert "codec" not in body["message"].lower()
    assert "position" not in body["message"].lower()


@pytest.mark.parametrize("bad_name", ["..", "."])
def test_upload_rejects_invalid_filename(bad_name: str) -> None:
    response = client.post(
        "/api/v1/ingestion/upload",
        files={"file": (bad_name, b"hello", "text/plain")},
    )

    assert response.status_code == 400
    assert response.json()["error_code"] == "DOCUMENT_READ_ERROR"


def test_ingest_text_rejects_oversized_payload_with_413(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(api_routes, "settings", replace(settings, max_file_size_bytes=20))

    response = client.post(
        "/api/v1/ingestion/text",
        json={"source_file": "large.txt", "content": "Nội dung tiếng Việt vượt giới hạn byte."},
    )

    assert response.status_code == 413
    assert response.json()["error_code"] == "PAYLOAD_TOO_LARGE"


@pytest.mark.parametrize("bad_source", ["   ", "..", ".", "bad\x00name.txt"])
def test_ingest_text_rejects_invalid_source_file(bad_source: str) -> None:
    response = client.post(
        "/api/v1/ingestion/text",
        json={"source_file": bad_source, "content": "Nội dung hợp lệ."},
    )

    assert response.status_code == 422
    assert response.json()["error_code"] == "VALIDATION_ERROR"


@pytest.mark.parametrize("bad_path", ["file\x00.txt", ".", "   "])
def test_ingest_file_rejects_null_byte_and_base_dir_path(bad_path: str) -> None:
    response = client.post(
        "/api/v1/ingestion/file",
        json={"file_path": bad_path},
    )

    assert response.status_code == 403
    assert response.json()["error_code"] == "ACCESS_DENIED_PATH"


def test_security_and_correlation_headers_present() -> None:
    response = client.get("/health", headers={"X-Request-ID": "trace-abc-123"})

    assert response.status_code == 200
    assert response.headers["X-Request-ID"] == "trace-abc-123"
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["X-Frame-Options"] == "DENY"
    assert response.headers["Referrer-Policy"] == "no-referrer"

    invalid_id_resp = client.get("/health", headers={"X-Request-ID": "bad id with spaces\r\n"})
    assert invalid_id_resp.headers["X-Request-ID"] != "bad id with spaces\r\n"
    assert len(invalid_id_resp.headers["X-Request-ID"]) > 0


def test_unexpected_error_handler_sanitizes_internal_details() -> None:
    test_app = create_app()

    @test_app.get("/_test_boom")
    def boom() -> None:
        raise RuntimeError("secret-internal-detail-should-not-leak")

    local_client = TestClient(test_app, raise_server_exceptions=False)
    response = local_client.get("/_test_boom", headers={"X-Request-ID": "req-err-01"})

    assert response.status_code == 500
    body = response.json()
    assert body["error_code"] == "INTERNAL_SERVER_ERROR"
    assert body["detail"] == "request_id=req-err-01"
    assert "secret-internal-detail" not in str(body)


@pytest.mark.parametrize(
    ("chunk_size", "chunk_overlap", "max_bytes"),
    [
        (0, 0, 100),
        (100, -1, 100),
        (100, 100, 100),
        (100, 10, 0),
    ],
)
def test_validate_settings_fails_fast_on_invalid_values(
    chunk_size: int, chunk_overlap: int, max_bytes: int
) -> None:
    with pytest.raises(ValueError):
        _validate_settings(chunk_size, chunk_overlap, max_bytes)
