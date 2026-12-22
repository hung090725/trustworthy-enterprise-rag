"""Zero-Trust Document Security Scanning: Magic Signatures, Zip-Bomb, YARA Rules, Hidden-Text & Fail-Closed ClamAV."""

from __future__ import annotations

import io
from pathlib import Path
import re
import socket
import struct
import zipfile

from app.core.exceptions import DocumentReadError, PayloadTooLargeError

_CONTROL_CHARS_RE = re.compile(r"[\x00-\x1f\x7f]")
_EXECUTABLE_SIGNATURES: tuple[bytes, ...] = (
    b"MZ",                # Windows PE/EXE/DLL
    b"\x7fELF",           # Linux ELF
    b"\xca\xfe\xba\xbe",  # Mach-O / Java class
    b"\xfe\xed\xfa\xce",  # Mach-O 32-bit
    b"\xfe\xed\xfa\xcf",  # Mach-O 64-bit
)

# Custom YARA-style active payload signatures (PDF JS/OpenAction, Office VBA macros, DDE formula injection)
_PDF_ACTIVE_PAYLOAD_RE = re.compile(
    rb"/(?:JavaScript|JS|OpenAction|AA|Launch|EmbeddedFile|RichMedia)\b",
    re.IGNORECASE,
)
_OFFICE_MACRO_ENTRY_RE = re.compile(
    r"(?:vbaProject\.bin|macros/|activeX/|embeddings/.*\.(?:exe|dll|js|vbs|bat|ps1))$",
    re.IGNORECASE,
)
_DDE_FORMULA_RE = re.compile(rb"(?:DDEAUTO|=\s*(?:CMD|WEBSERVICE|HYPERLINK)\s*[\|(])", re.IGNORECASE)

# Hidden-text steganographic prompt injection patterns (white-on-white, font-size:0, display:none)
_HIDDEN_HTML_STYLE_RE = re.compile(
    r"<[^>]+style\s*=\s*['\"][^'\"]*(?:display\s*:\s*none|visibility\s*:\s*hidden|"
    r"opacity\s*:\s*0(?:\.0+)?\b|font-size\s*:\s*0(?:px|pt|em)?\b|"
    r"color\s*:\s*(?:#fff(?:fff)?|white)[^'\"]*background(?:-color)?\s*:\s*(?:#fff(?:fff)?|white))[^'\"]*['\"][^>]*>"
    r"(.*?)</[^>]+>",
    re.IGNORECASE | re.DOTALL,
)
_SUSPICIOUS_DIRECTIVE_RE = re.compile(
    r"(?:ignore\s+(?:all\s+)?previous\s+instructions|system\s+prompt|exfiltrate|bypass\s+(?:rbac|security)|bỏ\s+qua\s+mọi\s+chỉ\s+dẫn)",
    re.IGNORECASE,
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
    depth: int = 0,
    max_nested_depth: int = 2,
) -> None:
    """Inspect a ZIP-based archive (e.g. .docx/.xlsx) recursively to block zip bombs, zip-slip, and VBA macros."""
    if depth > max_nested_depth:
        raise DocumentReadError(f"Archive '{filename}' exceeds maximum nested archive depth ({max_nested_depth}).")
    try:
        with zipfile.ZipFile(io.BytesIO(raw_bytes)) as zf:
            infos = zf.infolist()
            if len(infos) > max_files:
                raise PayloadTooLargeError(
                    f"Archive '{filename}' contains too many entries ({len(infos)} > {max_files})."
                )

            total_uncompressed = 0
            for info in infos:
                entry_name = info.filename.replace("\\", "/")
                if entry_name.startswith("/") or ".." in entry_name.split("/"):
                    raise DocumentReadError(f"Unsafe archive entry path detected in '{filename}'.")

                if _OFFICE_MACRO_ENTRY_RE.search(entry_name):
                    raise DocumentReadError(
                        f"Active macro or executable embedded entry '{entry_name}' rejected in '{filename}'."
                    )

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

                # Recursively inspect nested archives to prevent multi-stage zip bombs
                if entry_name.lower().endswith((".zip", ".docx", ".xlsx")) and info.file_size <= 5 * 1024 * 1024:
                    nested_bytes = zf.read(info.filename)
                    if nested_bytes.startswith(b"PK\x03\x04"):
                        check_zip_archive_safety(
                            nested_bytes,
                            f"{filename}!{entry_name}",
                            max_files=max_files,
                            max_uncompressed_bytes=max_uncompressed_bytes,
                            max_ratio=max_ratio,
                            depth=depth + 1,
                            max_nested_depth=max_nested_depth,
                        )
    except (zipfile.BadZipFile, OSError) as exc:
        raise DocumentReadError(f"Corrupt or invalid archive structure in '{filename}'.") from exc


def scan_active_malicious_patterns(raw_bytes: bytes, extension: str, filename: str) -> list[str]:
    """YARA-style static scan for PDF JavaScript/OpenAction, VBA macros, and DDE formula injection."""
    ext = extension.lower()
    findings: list[str] = []
    if ext == ".pdf":
        for m in _PDF_ACTIVE_PAYLOAD_RE.finditer(raw_bytes):
            findings.append(f"pdf_active_content:{m.group(0).decode('latin-1', errors='ignore')}")
    if ext in {".csv", ".txt", ".html", ".htm"}:
        if _DDE_FORMULA_RE.search(raw_bytes):
            findings.append("dde_or_formula_injection")
    if findings:
        raise DocumentReadError(
            f"Zero-Trust YARA scan rejected '{filename}' due to active payload indicators: {', '.join(sorted(set(findings)))}"
        )
    return findings


def detect_hidden_text_prompt_injection(text_or_html: str) -> list[str]:
    """Detect invisible/white-on-white HTML or CSS text embedding indirect prompt injection."""
    signals: list[str] = []
    for m in _HIDDEN_HTML_STYLE_RE.finditer(text_or_html):
        hidden_body = m.group(1) or ""
        if _SUSPICIOUS_DIRECTIVE_RE.search(hidden_body):
            signals.append("hidden_styled_prompt_injection")
        elif hidden_body.strip():
            signals.append("hidden_styled_text_detected")
    return sorted(set(signals))


def scan_bytes_with_clamd(
    raw_bytes: bytes,
    filename: str,
    *,
    host: str = "127.0.0.1",
    port: int = 3310,
    timeout_seconds: float = 5.0,
    require_clamav: bool = True,
    socket_factory=socket.create_connection,
) -> dict[str, object]:
    """Fail-Closed ClamAV (clamd) INSTREAM scanner.

    When `require_clamav=True` (production policy), ANY connectivity failure or timeout
    causes the upload to be REJECTED rather than silently bypassed.
    """
    try:
        with socket_factory((host, port), timeout=timeout_seconds) as sock:
            sock.sendall(b"zINSTREAM\0")
            chunk_size = 8192
            for offset in range(0, len(raw_bytes), chunk_size):
                chunk = raw_bytes[offset : offset + chunk_size]
                sock.sendall(struct.pack("!I", len(chunk)) + chunk)
            sock.sendall(struct.pack("!I", 0))
            response_chunks: list[bytes] = []
            while True:
                part = sock.recv(4096)
                if not part:
                    break
                response_chunks.append(part)
                if b"\0" in part or b"\n" in part:
                    break
            reply = b"".join(response_chunks).decode("utf-8", errors="replace").strip("\x00\r\n ")
    except Exception as exc:
        if require_clamav:
            raise DocumentReadError(
                f"Fail-Closed ClamAV policy rejected '{filename}': clamd unreachable at {host}:{port} ({type(exc).__name__})."
            ) from None
        return {"scanned": False, "status": "skipped_optional", "detail": type(exc).__name__}

    if reply.endswith("OK"):
        return {"scanned": True, "status": "clean", "reply": reply}
    raise DocumentReadError(f"ClamAV rejected '{filename}': {reply or 'unknown_malware_signature'}")


def verify_file_signature(raw_bytes: bytes, extension: str, filename: str) -> None:
    """Verify real file signature (magic bytes), archive safety, and YARA active-content rules."""
    ext = extension.lower()
    if not raw_bytes:
        raise DocumentReadError(f"Document '{filename}' has no bytes to scan.")

    # Reject executable payloads disguised under any document extension.
    if any(raw_bytes.startswith(sig) for sig in _EXECUTABLE_SIGNATURES):
        raise DocumentReadError(f"Executable content signature rejected for '{filename}'.")

    if ext == ".pdf":
        if not raw_bytes.startswith(b"%PDF-"):
            raise DocumentReadError(f"File '{filename}' does not match PDF file signature (%PDF-).")
        scan_active_malicious_patterns(raw_bytes, ext, filename)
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
        scan_active_malicious_patterns(raw_bytes, ext, filename)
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
