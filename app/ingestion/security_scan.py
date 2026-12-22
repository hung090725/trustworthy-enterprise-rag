"""Document security scanning: filename sanitization, magic signatures, archive bomb and resource guards."""

import io
from pathlib import Path
import re
import zipfile

from app.core.exceptions import DocumentReadError, PayloadTooLargeError

_CONTROL_CHARS_RE = re.compile(r"[\x00-\x1f\x7f]")
_EXECUTABLE_SIGNATURES: tuple[bytes, ...] = (
    b"MZ",              # Windows PE/EXE/DLL
    b"\x7fELF",         # Linux ELF
    b"\xca\xfe\xba\xbe",  # Mach-O / Java class
    b"\xfe\xed\xfa\xce",  # Mach-O 32-bit
    b"\xfe\xed\xfa\xcf",  # Mach-O 64-bit
)

DEFAULT_MAX_ZIP_FILES = 2000
DEFAULT_MAX_ZIP_UNCOMPRESSED_BYTES = 50 * 1024 * 1024  # 50 MB
DEFAULT_MAX_ZIP_COMPRESSION_RATIO = 100.0
DEFAULT_MAX_PDF_PAGES = 200
DEFAULT_MAX_EXTRACTED_CHARS = 2_000_000


def sanitize_filename(raw_name: str | None) -> str:
    """Never trust client-supplied filenames; strip paths, control chars, and invalid names."""
    if raw_name is None or "\x00" in raw_name:
        raise DocumentReadError("Uploaded file must have a valid filename.")
    cleaned = _CONTROL_CHARS_RE.sub("", raw_name.replace("\\", "/"))
    safe_name = Path(cleaned).name.strip()
    if not safe_name or safe_name in {".", ".."}:
        raise DocumentReadError("Uploaded file must have a valid filename.")
    if len(safe_name) > 255:
        raise DocumentReadError("Filename exceeds maximum allowed length (255 characters).")
    return safe_name


def check_zip_archive_safety(
    raw_bytes: bytes,
    filename: str,
    *,
    max_files: int = DEFAULT_MAX_ZIP_FILES,
    max_uncompressed_bytes: int = DEFAULT_MAX_ZIP_UNCOMPRESSED_BYTES,
    max_ratio: float = DEFAULT_MAX_ZIP_COMPRESSION_RATIO,
) -> None:
    """Inspect a ZIP-based archive (e.g. .docx) to block archive/zip bombs before parsing."""
    try:
        with zipfile.ZipFile(io.BytesIO(raw_bytes)) as zf:
            infos = zf.infolist()
    except (zipfile.BadZipFile, OSError) as exc:
        raise DocumentReadError(f"Corrupt or invalid archive structure in '{filename}'.") from exc

    if len(infos) > max_files:
        raise PayloadTooLargeError(
            f"Archive '{filename}' contains too many entries ({len(infos)} > {max_files})."
        )

    total_uncompressed = 0
    for info in infos:
        # Guard against zip-slip entry names inside the archive
        entry_name = info.filename.replace("\\", "/")
        if entry_name.startswith("/") or ".." in entry_name.split("/"):
            raise DocumentReadError(f"Unsafe archive entry path detected in '{filename}'.")

        total_uncompressed += max(0, info.file_size)
        if total_uncompressed > max_uncompressed_bytes:
            raise PayloadTooLargeError(
                f"Archive '{filename}' uncompressed content exceeds safety limit ({max_uncompressed_bytes} bytes)."
            )

        if info.compress_size > 0:
            ratio = info.file_size / info.compress_size
            if ratio > max_ratio:
                raise PayloadTooLargeError(
                    f"Archive '{filename}' triggered zip-bomb compression ratio guard ({ratio:.1f}x)."
                )


def verify_file_signature(raw_bytes: bytes, extension: str, filename: str) -> None:
    """Verify real file signature (magic bytes) matches the declared extension."""
    ext = extension.lower()
    if not raw_bytes:
        raise DocumentReadError(f"Document '{filename}' has no bytes to scan.")

    # Reject executable payloads disguised under any document extension.
    if any(raw_bytes.startswith(sig) for sig in _EXECUTABLE_SIGNATURES):
        raise DocumentReadError(f"Executable content signature rejected for '{filename}'.")

    if ext == ".pdf":
        if not raw_bytes.startswith(b"%PDF-"):
            raise DocumentReadError(f"File '{filename}' does not match PDF file signature (%PDF-).")
        return

    if ext in {".docx", ".xlsx"}:
        if not raw_bytes.startswith(b"PK\x03\x04"):
            raise DocumentReadError(f"File '{filename}' does not match {ext.upper().lstrip('.')}/ZIP file signature.")
        check_zip_archive_safety(raw_bytes, filename)
        return

    if ext in {".txt", ".md", ".csv", ".html", ".htm"}:
        # Plain-text formats must not contain binary NUL bytes.
        if b"\x00" in raw_bytes[:8192]:
            raise DocumentReadError(f"Binary content detected inside text file '{filename}'.")
        return

    if ext in {".jpg", ".jpeg"}:
        if not raw_bytes.startswith(b"\xff\xd8\xff"):
            raise DocumentReadError(f"File '{filename}' does not match JPEG image signature.")
        return

    if ext == ".png":
        if not raw_bytes.startswith(b"\x89PNG\r\n\x1a\n"):
            raise DocumentReadError(f"File '{filename}' does not match PNG image signature.")
        return

    if ext == ".webp":
        if not (raw_bytes.startswith(b"RIFF") and raw_bytes[8:12] == b"WEBP"):
            raise DocumentReadError(f"File '{filename}' does not match WEBP image signature.")
        return


def check_extracted_text_limit(
    text: str,
    filename: str,
    *,
    max_chars: int = DEFAULT_MAX_EXTRACTED_CHARS,
) -> None:
    """Bound parsed text length to protect downstream chunker and embedding quota."""
    if len(text) > max_chars:
        raise PayloadTooLargeError(
            f"Extracted text from '{filename}' exceeds limit ({len(text)} > {max_chars} chars)."
        )
