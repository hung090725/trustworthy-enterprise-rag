"""Unit tests for text cleaning and normalization."""

import unicodedata

from app.ingestion.cleaner import clean_text


def test_clean_text_normalizes_whitespace_and_crlf() -> None:
    raw = "  Dòng   một\t\tnhiều   khoảng   trắng  \r\n  Dòng   hai \r\n"
    cleaned = clean_text(raw)

    assert cleaned == "Dòng một nhiều khoảng trắng\nDòng hai"
    assert "\r" not in cleaned
    assert "\t" not in cleaned


def test_clean_text_collapses_excessive_blank_lines() -> None:
    raw = "Đoạn 1.\n\n\n\n\nĐoạn 2.\n   \n   \nĐoạn 3."
    cleaned = clean_text(raw)

    assert cleaned == "Đoạn 1.\n\nĐoạn 2.\n\nĐoạn 3."


def test_clean_text_preserves_vietnamese_and_normalizes_to_nfc() -> None:
    # Construct decomposed Vietnamese (NFD) and verify NFC preservation
    nfd_text = unicodedata.normalize("NFD", "Quy trình kiểm chứng dữ liệu tiếng Việt: Đặng Văn Mẫu.")
    cleaned = clean_text(f"   {nfd_text}   ")

    assert unicodedata.is_normalized("NFC", cleaned)
    assert cleaned == "Quy trình kiểm chứng dữ liệu tiếng Việt: Đặng Văn Mẫu."


def test_clean_text_empty_and_whitespace_only_returns_empty_string() -> None:
    assert clean_text("") == ""
    assert clean_text("   \n\t\r\n   ") == ""
