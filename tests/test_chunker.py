"""Unit tests for text chunking, overlap verification, metadata, and error cases."""

import pytest

from app.core.exceptions import InvalidChunkConfigError
from app.ingestion.chunker import chunk_text


def test_chunk_short_text_returns_single_chunk_with_exact_metadata() -> None:
    text = "Chính sách nghỉ phép ngắn gọn của ABC Corporation."
    chunks = chunk_text(text=text, source_file="02_chinh_sach_nghi_phep.txt", chunk_size=200, chunk_overlap=50)

    assert len(chunks) == 1
    chunk = chunks[0]
    assert chunk.source_file == "02_chinh_sach_nghi_phep.txt"
    assert chunk.chunk_index == 0
    assert chunk.content == text
    assert chunk.start_position == 0
    assert chunk.end_position == len(text)
    assert text[chunk.start_position : chunk.end_position] == chunk.content


def test_chunk_empty_or_whitespace_returns_empty_list() -> None:
    assert chunk_text("", source_file="empty.txt", chunk_size=100, chunk_overlap=20) == []
    assert chunk_text("   \n\t  ", source_file="ws.txt", chunk_size=100, chunk_overlap=20) == []


def test_chunk_long_text_preserves_order_coverage_and_metadata() -> None:
    sentences = [
        f"Bước {i}: Kiểm tra chất lượng tri thức doanh nghiệp và phân quyền bảo mật."
        for i in range(1, 15)
    ]
    text = " ".join(sentences)

    chunks = chunk_text(text=text, source_file="long_doc.txt", chunk_size=150, chunk_overlap=30)

    assert len(chunks) > 3
    assert chunks[0].start_position == 0
    assert chunks[-1].end_position == len(text)

    for idx, chunk in enumerate(chunks):
        assert chunk.source_file == "long_doc.txt"
        assert chunk.chunk_index == idx
        assert len(chunk.content) <= 150
        assert chunk.start_position < chunk.end_position
        assert text[chunk.start_position : chunk.end_position] == chunk.content

        if idx > 0:
            prev = chunks[idx - 1]
            # Next chunk must advance forward and never leave a gap (no dropped content)
            assert chunk.start_position > prev.start_position
            assert chunk.start_position <= prev.end_position


def test_chunk_overlap_matches_actual_shared_content() -> None:
    text = " ".join(f"tu_{i:02d}" for i in range(60))
    chunk_size = 80
    chunk_overlap = 20

    chunks = chunk_text(text=text, source_file="overlap.txt", chunk_size=chunk_size, chunk_overlap=chunk_overlap)

    assert len(chunks) >= 3
    for i in range(len(chunks) - 1):
        current_chunk = chunks[i]
        next_chunk = chunks[i + 1]
        overlap_len = current_chunk.end_position - next_chunk.start_position
        assert overlap_len >= chunk_overlap

        shared_from_current = current_chunk.content[-overlap_len:]
        shared_from_next = next_chunk.content[:overlap_len]
        assert shared_from_current == shared_from_next


def test_chunk_unbreakable_string_makes_progress_and_exact_overlap() -> None:
    text = "x" * 250
    chunks = chunk_text(text=text, source_file="solid.txt", chunk_size=100, chunk_overlap=25)

    assert len(chunks) == 3
    assert chunks[0].start_position == 0 and chunks[0].end_position == 100
    assert chunks[1].start_position == 75 and chunks[1].end_position == 175
    assert chunks[2].start_position == 150 and chunks[2].end_position == 250


@pytest.mark.parametrize(
    ("chunk_size", "chunk_overlap"),
    [
        (0, 0),
        (-10, 0),
        (100, -1),
        (100, 100),
        (100, 150),
        (True, 0),
        (100, False),
    ],
)
def test_invalid_chunk_configuration_raises_error(chunk_size: int, chunk_overlap: int) -> None:
    with pytest.raises(InvalidChunkConfigError) as exc_info:
        chunk_text(text="Nội dung hợp lệ.", source_file="cfg.txt", chunk_size=chunk_size, chunk_overlap=chunk_overlap)

    assert exc_info.value.status_code == 422
    assert exc_info.value.error_code == "INVALID_CHUNK_CONFIG"


def test_chunk_zero_overlap_has_no_gap_and_no_overlap() -> None:
    text = " ".join(f"phan_{i:02d}" for i in range(40))
    chunks = chunk_text(text=text, source_file="zero_overlap.txt", chunk_size=60, chunk_overlap=0)

    assert len(chunks) >= 2
    for idx in range(len(chunks) - 1):
        assert chunks[idx].end_position == chunks[idx + 1].start_position
    assert chunks[-1].end_position == len(text)


def test_chunk_exact_size_returns_single_chunk() -> None:
    text = "A" * 50
    chunks = chunk_text(text=text, source_file="exact.txt", chunk_size=50, chunk_overlap=10)

    assert len(chunks) == 1
    assert chunks[0].start_position == 0
    assert chunks[0].end_position == 50
    assert chunks[0].content == text
