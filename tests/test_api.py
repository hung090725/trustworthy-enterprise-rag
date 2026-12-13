"""Integration tests for FastAPI Document Ingestion endpoints."""

from dataclasses import replace
from pathlib import Path
from fastapi.testclient import TestClient
import pytest

from app.api import routes as api_routes
from app.core.config import settings
from main import app

client = TestClient(app)


def test_health_endpoint() -> None:
    response = client.get("/health")

    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert data["module"] == "Document Ingestion & Chunking"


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
