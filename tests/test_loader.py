"""Unit tests for DocumentLoader (TXT loading, validation, and error handling)."""

from pathlib import Path
import pytest

from app.core.exceptions import (
    AccessDeniedPathError,
    DocumentNotFoundError,
    DocumentReadError,
    EmptyDocumentError,
    PayloadTooLargeError,
    UnsupportedFormatError,
)
from app.ingestion.loader import TextDocumentLoader, load_document


def test_load_valid_vietnamese_txt_file(tmp_path: Path) -> None:
    sample_file = tmp_path / "tai_lieu_hop_le.txt"
    expected_text = "Quy trình làm việc ABC Corporation.\nBảo mật dữ liệu tiếng Việt có dấu: ă, â, đ, ê, ô, ơ, ư."
    sample_file.write_text(expected_text, encoding="utf-8")

    loaded = load_document(sample_file)

    assert loaded.source_file == "tai_lieu_hop_le.txt"
    assert loaded.file_extension == ".txt"
    assert loaded.content == expected_text
    assert loaded.size_bytes == sample_file.stat().st_size


def test_load_txt_with_utf8_bom_strips_bom(tmp_path: Path) -> None:
    sample_file = tmp_path / "bom_file.txt"
    raw_text = "Nội dung có UTF-8 BOM ở đầu file."
    sample_file.write_bytes(b"\xef\xbb\xbf" + raw_text.encode("utf-8"))

    loaded = load_document(sample_file)

    assert loaded.content == raw_text
    assert not loaded.content.startswith("\ufeff")


def test_load_non_existent_file_raises_not_found(tmp_path: Path) -> None:
    missing_file = tmp_path / "khong_ton_tai.txt"

    with pytest.raises(DocumentNotFoundError) as exc_info:
        load_document(missing_file)

    assert exc_info.value.status_code == 404
    assert exc_info.value.error_code == "DOCUMENT_NOT_FOUND"


def test_load_empty_file_raises_empty_document(tmp_path: Path) -> None:
    empty_file = tmp_path / "empty.txt"
    empty_file.write_text("", encoding="utf-8")

    with pytest.raises(EmptyDocumentError) as exc_info:
        load_document(empty_file)

    assert exc_info.value.status_code == 400
    assert exc_info.value.error_code == "EMPTY_DOCUMENT"


def test_load_whitespace_only_file_raises_empty_document(tmp_path: Path) -> None:
    ws_file = tmp_path / "whitespace_only.txt"
    ws_file.write_text("   \n\t\r\n   ", encoding="utf-8")

    with pytest.raises(EmptyDocumentError):
        load_document(ws_file)


def test_load_unsupported_extension_raises_unsupported_format(tmp_path: Path) -> None:
    pdf_file = tmp_path / "report.pdf"
    pdf_file.write_bytes(b"%PDF-1.4 fake content")

    with pytest.raises(UnsupportedFormatError) as exc_info:
        load_document(pdf_file)

    assert exc_info.value.status_code == 415
    assert exc_info.value.error_code == "UNSUPPORTED_FORMAT"


def test_load_invalid_utf8_bytes_raises_read_error(tmp_path: Path) -> None:
    bad_file = tmp_path / "invalid_encoding.txt"
    bad_file.write_bytes(b"\xff\xfe\xfa\xfb")

    with pytest.raises(DocumentReadError) as exc_info:
        load_document(bad_file)

    assert exc_info.value.error_code == "DOCUMENT_READ_ERROR"


def test_load_directory_path_raises_read_error(tmp_path: Path) -> None:
    with pytest.raises(DocumentReadError):
        load_document(tmp_path)


def test_loader_rejects_file_exceeding_max_size(tmp_path: Path) -> None:
    large_file = tmp_path / "too_large.txt"
    large_file.write_text("A" * 200, encoding="utf-8")
    loader = TextDocumentLoader(max_file_size_bytes=50)

    with pytest.raises(DocumentReadError, match="exceeds maximum allowed size"):
        loader.load(large_file)


def test_loader_raises_payload_too_large_error_413(tmp_path: Path) -> None:
    large_file = tmp_path / "too_large_413.txt"
    large_file.write_text("B" * 100, encoding="utf-8")
    loader = TextDocumentLoader(max_file_size_bytes=20)

    with pytest.raises(PayloadTooLargeError) as exc_info:
        loader.load(large_file)

    assert exc_info.value.status_code == 413
    assert exc_info.value.error_code == "PAYLOAD_TOO_LARGE"


def test_loader_enforces_allowed_dir_boundary(tmp_path: Path) -> None:
    allowed_dir = tmp_path / "allowed"
    allowed_dir.mkdir()
    outside_file = tmp_path / "outside.txt"
    outside_file.write_text("Secret outside allowed dir", encoding="utf-8")

    with pytest.raises(AccessDeniedPathError) as exc_info:
        load_document(outside_file, allowed_dir=allowed_dir)

    assert exc_info.value.status_code == 403
    assert exc_info.value.error_code == "ACCESS_DENIED_PATH"

    with pytest.raises(AccessDeniedPathError):
        load_document(allowed_dir, allowed_dir=allowed_dir)
