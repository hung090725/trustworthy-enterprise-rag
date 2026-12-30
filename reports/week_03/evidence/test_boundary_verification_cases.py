"""Bằng chứng chạy thử bằng máy (pytest) cho mã test biên do Skill `kiem-chung-test-bien-pytest` sinh ra.

Tệp này nằm trong `reports/week_03/evidence/` để xác minh rằng toàn bộ các ca test biên
do skill sinh ra ở Ca thử 1 (TextDocumentLoader) và Ca thử 2 (validate_chunk_config)
chạy thực tế và PASS 100% trên mã nguồn dự án `trustworthy-enterprise-rag`.
"""

from pathlib import Path
import pytest

from app.core.exceptions import InvalidChunkConfigError, PayloadTooLargeError
from app.ingestion.chunker import validate_chunk_config
from app.ingestion.loader import TextDocumentLoader


# === CA THỬ 1: TextDocumentLoader.max_file_size_bytes (app/ingestion/loader.py:L94-L122, L331-L360) ===

def test_text_loader_size_below_limit_n_minus_1_succeeds(tmp_path: Path) -> None:
    limit = 50
    sample_file = tmp_path / "size_n_minus_1.txt"
    sample_file.write_bytes(b"a" * (limit - 1))
    loader = TextDocumentLoader(max_file_size_bytes=limit)

    loaded = loader.load(sample_file)

    assert loaded.size_bytes == limit - 1
    assert loaded.content == "a" * (limit - 1)


def test_text_loader_size_exact_limit_n_succeeds(tmp_path: Path) -> None:
    limit = 50
    sample_file = tmp_path / "size_exact_n.txt"
    sample_file.write_bytes(b"a" * limit)
    loader = TextDocumentLoader(max_file_size_bytes=limit)

    loaded = loader.load(sample_file)

    assert loaded.size_bytes == limit
    assert loaded.content == "a" * limit


def test_text_loader_size_above_limit_n_plus_1_raises_payload_too_large(tmp_path: Path) -> None:
    limit = 50
    sample_file = tmp_path / "size_n_plus_1.txt"
    sample_file.write_bytes(b"a" * (limit + 1))
    loader = TextDocumentLoader(max_file_size_bytes=limit)

    with pytest.raises(PayloadTooLargeError) as exc_info:
        loader.load(sample_file)

    assert exc_info.value.status_code == 413
    assert exc_info.value.error_code == "PAYLOAD_TOO_LARGE"


@pytest.mark.parametrize("invalid_limit", [0, -1])
def test_text_loader_non_positive_max_size_raises_payload_too_large(
    tmp_path: Path, invalid_limit: int
) -> None:
    sample_file = tmp_path / "one_byte.txt"
    sample_file.write_bytes(b"a")
    loader = TextDocumentLoader(max_file_size_bytes=invalid_limit)

    with pytest.raises(PayloadTooLargeError) as exc_info:
        loader.load(sample_file)

    assert exc_info.value.status_code == 413
    assert exc_info.value.error_code == "PAYLOAD_TOO_LARGE"


def test_text_loader_invalid_type_max_size_raises_type_error(tmp_path: Path) -> None:
    sample_file = tmp_path / "one_byte_type_err.txt"
    sample_file.write_bytes(b"a")
    loader = TextDocumentLoader(max_file_size_bytes="50")  # type: ignore[arg-type]

    with pytest.raises(TypeError):
        loader.load(sample_file)


# === CA THỬ 2: validate_chunk_config (app/ingestion/chunker.py:L19-L28) ===

@pytest.mark.parametrize(
    ("chunk_size", "chunk_overlap"),
    [
        (1, 0),
        (100, 0),
        (100, 99),
    ],
)
def test_validate_chunk_config_valid_boundaries_succeed(
    chunk_size: int, chunk_overlap: int
) -> None:
    assert validate_chunk_config(chunk_size=chunk_size, chunk_overlap=chunk_overlap) is None


@pytest.mark.parametrize(
    ("chunk_size", "chunk_overlap"),
    [
        (0, 0),
        (-1, 0),
        (100, -1),
        (100, 100),
        (100, 101),
    ],
)
def test_validate_chunk_config_out_of_bound_raises_error(
    chunk_size: int, chunk_overlap: int
) -> None:
    with pytest.raises(InvalidChunkConfigError) as exc_info:
        validate_chunk_config(chunk_size=chunk_size, chunk_overlap=chunk_overlap)

    assert exc_info.value.status_code == 422
    assert exc_info.value.error_code == "INVALID_CHUNK_CONFIG"


@pytest.mark.parametrize(
    ("chunk_size", "chunk_overlap"),
    [
        (False, 0),
        (100, True),
        (100.0, 10),
        (100, 10.5),
        ("100", 10),
        (100, "10"),
        (None, 0),
        (100, None),
    ],
)
def test_validate_chunk_config_invalid_types_raises_error(
    chunk_size: object, chunk_overlap: object
) -> None:
    with pytest.raises(InvalidChunkConfigError) as exc_info:
        validate_chunk_config(chunk_size=chunk_size, chunk_overlap=chunk_overlap)  # type: ignore[arg-type]

    assert exc_info.value.status_code == 422
    assert exc_info.value.error_code == "INVALID_CHUNK_CONFIG"
