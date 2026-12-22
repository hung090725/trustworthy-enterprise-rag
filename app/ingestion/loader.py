"""Document loader module supporting TXT, MD, HTML, CSV, PDF, and DOCX with security scanning."""

from abc import ABC, abstractmethod
from collections.abc import Callable
import csv
from dataclasses import dataclass
from html.parser import HTMLParser
import io
from pathlib import Path

from docx import Document as DocxFile
from openpyxl import load_workbook
from pypdf import PdfReader

from app.core.config import settings
from app.core.exceptions import (
    AccessDeniedPathError,
    DocumentNotFoundError,
    DocumentReadError,
    EmptyDocumentError,
    PayloadTooLargeError,
    UnsupportedFormatError,
)
from app.ingestion.security_scan import (
    DEFAULT_MAX_EXTRACTED_CHARS,
    DEFAULT_MAX_PDF_PAGES,
    check_extracted_text_limit,
    verify_file_signature,
)


@dataclass(frozen=True)
class LoadedDocument:
    """Represents a raw loaded document before cleaning."""

    source_file: str
    file_extension: str
    content: str
    size_bytes: int


class BaseDocumentLoader(ABC):
    """Abstract base class for document loaders (TXT, MD, HTML, CSV, PDF, DOCX)."""

    supported_extensions: tuple[str, ...] = ()

    @abstractmethod
    def load(self, file_path: Path) -> LoadedDocument:
        """Load and validate a document from disk."""


class _SafeTextHTMLParser(HTMLParser):
    """Extracts readable text, headings, and table rows while dropping scripts/styles."""

    _SKIP_TAGS = frozenset({"script", "style", "noscript", "svg", "head"})
    _BLOCK_TAGS = frozenset({"p", "div", "br", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6"})
    _HEADING_TAGS = {"h1": "# ", "h2": "## ", "h3": "### ", "h4": "#### "}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._skip_depth = 0
        self._chunks: list[str] = []

    def handle_starttag(self, tag: str, _attrs: list[tuple[str, str | None]]) -> None:
        low = tag.lower()
        if low in self._SKIP_TAGS:
            self._skip_depth += 1
            return
        if self._skip_depth:
            return
        if low in self._HEADING_TAGS:
            self._chunks.append("\n\n" + self._HEADING_TAGS[low])
        elif low == "td" or low == "th":
            self._chunks.append(" | ")
        elif low in self._BLOCK_TAGS:
            self._chunks.append("\n")

    def handle_endtag(self, tag: str) -> None:
        low = tag.lower()
        if low in self._SKIP_TAGS and self._skip_depth > 0:
            self._skip_depth -= 1
            return
        if not self._skip_depth and low in self._BLOCK_TAGS:
            self._chunks.append("\n")

    def handle_data(self, data: str) -> None:
        if not self._skip_depth and data:
            self._chunks.append(data)

    def get_text(self) -> str:
        return "".join(self._chunks)


def _validate_file_for_load(
    file_path: Path,
    supported_extensions: tuple[str, ...],
    max_file_size_bytes: int,
) -> tuple[str, int]:
    """Validate existence, regular file, extension, non-zero size, and max size."""
    if not file_path.exists():
        raise DocumentNotFoundError(f"Document file not found: {file_path.name}")
    if not file_path.is_file():
        raise DocumentReadError(f"Path is not a regular file: {file_path.name}")

    extension = file_path.suffix.lower()
    if extension not in supported_extensions:
        raise UnsupportedFormatError(
            f"Unsupported file format '{extension or 'none'}'. Supported formats: {', '.join(supported_extensions)}"
        )

    try:
        size_bytes = file_path.stat().st_size
    except OSError as exc:
        raise DocumentReadError(f"Cannot inspect file metadata for '{file_path.name}'.") from exc

    if size_bytes == 0:
        raise EmptyDocumentError(f"Document '{file_path.name}' is empty (0 bytes).")
    if size_bytes > max_file_size_bytes:
        raise PayloadTooLargeError(
            f"Document '{file_path.name}' exceeds maximum allowed size ({max_file_size_bytes} bytes)."
        )
    return extension, size_bytes


def _parse_csv_bytes(raw_bytes: bytes, filename: str) -> str:
    try:
        decoded = raw_bytes.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise DocumentReadError(f"Failed to decode CSV '{filename}' as valid UTF-8.") from exc

    reader = csv.reader(io.StringIO(decoded))
    rows = [row for row in reader if any(cell.strip() for cell in row)]
    if not rows:
        raise EmptyDocumentError(f"CSV document '{filename}' contains no non-empty rows.")

    header = " | ".join(cell.strip() for cell in rows[0])
    body_lines = [header, "-" * min(len(header), 40)]
    for row in rows[1:]:
        body_lines.append(" | ".join(cell.strip() for cell in row))
    return "\n".join(body_lines)


def _parse_html_bytes(raw_bytes: bytes, filename: str) -> str:
    try:
        decoded = raw_bytes.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise DocumentReadError(f"Failed to decode HTML '{filename}' as valid UTF-8.") from exc

    parser = _SafeTextHTMLParser()
    parser.feed(decoded)
    parser.close()
    text = parser.get_text()
    if not text.strip():
        raise EmptyDocumentError(f"HTML document '{filename}' contains no readable text.")
    return text


def extract_text_from_bytes(
    raw_bytes: bytes,
    extension: str,
    filename: str,
    *,
    max_pages: int = DEFAULT_MAX_PDF_PAGES,
    max_extracted_chars: int = DEFAULT_MAX_EXTRACTED_CHARS,
    enable_ocr: bool = False,
    ocr_fn: Callable[[bytes, str], str] | None = None,
) -> str:
    """Security-scan and extract text from .txt, .md, .html, .htm, .csv, .pdf, or .docx bytes."""
    ext = extension.lower()
    verify_file_signature(raw_bytes, ext, filename)

    if ext in {".txt", ".md"}:
        try:
            content = raw_bytes.decode("utf-8-sig").replace("\r\n", "\n").replace("\r", "\n")
        except UnicodeDecodeError as exc:
            raise DocumentReadError(f"Failed to decode '{filename}' as valid UTF-8 text.") from exc
    elif ext in {".html", ".htm"}:
        content = _parse_html_bytes(raw_bytes, filename)
    elif ext == ".csv":
        content = _parse_csv_bytes(raw_bytes, filename)
    elif ext == ".pdf":
        try:
            reader = PdfReader(io.BytesIO(raw_bytes))
            page_count = len(reader.pages)
        except Exception as exc:
            raise DocumentReadError(f"Failed to parse PDF document '{filename}'.") from exc
        if page_count > max_pages:
            raise PayloadTooLargeError(
                f"PDF document '{filename}' exceeds maximum page limit ({page_count} > {max_pages})."
            )
        pages = []
        for page_num, page in enumerate(reader.pages, start=1):
            page_text = (page.extract_text() or "").strip()
            if page_text:
                pages.append(f"[[PAGE:{page_num}]]\n{page_text}")
        content = "\n\n".join(pages)
        if not content.strip():
            if enable_ocr:
                if ocr_fn is not None:
                    content = ocr_fn(raw_bytes, filename).strip()
                else:
                    from app.ingestion.ocr import extract_pdf_text_via_gemini_ocr

                    content = extract_pdf_text_via_gemini_ocr(raw_bytes, filename).strip()
            if not content.strip():
                raise EmptyDocumentError(f"PDF document '{filename}' contains no extractable text.")
    elif ext == ".docx":
        try:
            doc = DocxFile(io.BytesIO(raw_bytes))
            parts: list[str] = []
            for p in doc.paragraphs:
                txt = p.text.strip()
                if not txt:
                    continue
                style_name = (p.style.name or "").lower() if p.style else ""
                if style_name.startswith("heading"):
                    digits = "".join(ch for ch in style_name if ch.isdigit())
                    level = max(1, min(4, int(digits))) if digits else 2
                    parts.append(f"{'#' * level} {txt}")
                else:
                    parts.append(txt)
            for table in doc.tables:
                for row in table.rows:
                    row_text = " | ".join(cell.text.strip() for cell in row.cells if cell.text.strip())
                    if row_text:
                        parts.append(row_text)
        except Exception as exc:
            raise DocumentReadError(f"Failed to parse DOCX document '{filename}'.") from exc
        content = "\n".join(parts)
        if not content.strip():
            raise EmptyDocumentError(f"DOCX document '{filename}' contains no extractable text.")
    elif ext == ".xlsx":
        wb = None
        try:
            wb = load_workbook(io.BytesIO(raw_bytes), data_only=True)
            sheet_parts: list[str] = []
            for sheet_name in wb.sheetnames:
                ws = wb[sheet_name]
                # Expand merged cell values so multi-row/multi-col Japanese/Enterprise Excel Specs never lose headers
                merged_lookup: dict[tuple[int, int], str] = {}
                for m_range in ws.merged_cells.ranges:
                    top_val = ws.cell(row=m_range.min_row, column=m_range.min_col).value
                    if top_val is None or not str(top_val).strip():
                        continue
                    val_str = str(top_val).strip()
                    for r_idx in range(m_range.min_row, m_range.max_row + 1):
                        for c_idx in range(m_range.min_col, m_range.max_col + 1):
                            merged_lookup[(r_idx, c_idx)] = val_str

                rows_txt: list[str] = []
                max_cols = 0
                raw_rows: list[list[str]] = []
                for r_idx in range(1, (ws.max_row or 0) + 1):
                    row_vals: list[str] = []
                    has_value = False
                    for c_idx in range(1, (ws.max_column or 0) + 1):
                        cell_val = ws.cell(row=r_idx, column=c_idx).value
                        txt = str(cell_val).strip() if cell_val is not None else merged_lookup.get((r_idx, c_idx), "")
                        if txt:
                            has_value = True
                        row_vals.append(txt.replace("\n", " ").replace("|", "/"))
                    if has_value:
                        # Trim trailing empty cells per row
                        while row_vals and not row_vals[-1]:
                            row_vals.pop()
                        max_cols = max(max_cols, len(row_vals))
                        raw_rows.append(row_vals)

                if raw_rows:
                    for idx_r, r_vals in enumerate(raw_rows):
                        padded = r_vals + [""] * (max_cols - len(r_vals))
                        rows_txt.append("| " + " | ".join(padded) + " |")
                        if idx_r == 0 and max_cols > 0:
                            rows_txt.append("| " + " | ".join(["---"] * max_cols) + " |")

                # Extract embedded screenshots / diagrams inside Excel Spec sheets (common in JP/FPT projects)
                embedded_imgs = list(getattr(ws, "_images", []) or [])
                for img_idx, img_obj in enumerate(embedded_imgs, start=1):
                    img_note = f"[EMBEDDED_IMAGE sheet={sheet_name} index={img_idx}]"
                    if enable_ocr or ocr_fn is not None:
                        try:
                            img_bytes = img_obj._data() if callable(getattr(img_obj, "_data", None)) else b""
                            if img_bytes:
                                if ocr_fn is not None:
                                    img_text = ocr_fn(img_bytes, f"{filename}#{sheet_name}#img{img_idx}.png").strip()
                                else:
                                    from app.ingestion.ocr import extract_pdf_text_via_gemini_ocr

                                    img_text = extract_pdf_text_via_gemini_ocr(
                                        img_bytes,
                                        f"{filename}#{sheet_name}#img{img_idx}.png",
                                        mime_type="image/png",
                                    ).strip()
                                if img_text:
                                    img_note = f"{img_note}\n{img_text}"
                        except Exception:
                            pass
                    rows_txt.append(img_note)

                if rows_txt:
                    sheet_parts.append(f"## Sheet: {sheet_name}\n" + "\n".join(rows_txt))
        except Exception as exc:
            raise DocumentReadError(f"Failed to parse XLSX spreadsheet '{filename}'.") from exc
        finally:
            if wb is not None:
                wb.close()
        content = "\n\n".join(sheet_parts)
        if not content.strip():
            raise EmptyDocumentError(f"XLSX spreadsheet '{filename}' contains no extractable cells.")
    elif ext in {".jpg", ".jpeg", ".png", ".webp"}:
        mime_map = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".webp": "image/webp"}
        if not enable_ocr and ocr_fn is None:
            raise DocumentReadError(
                f"Image file '{filename}' requires enable_ocr=true for Vision OCR extraction."
            )
        if ocr_fn is not None:
            content = ocr_fn(raw_bytes, filename)
        else:
            from app.ingestion.ocr import extract_pdf_text_via_gemini_ocr

            content = extract_pdf_text_via_gemini_ocr(raw_bytes, filename, mime_type=mime_map[ext])
        if not content or not content.strip():
            raise EmptyDocumentError(f"No readable text extracted from image '{filename}'.")
    else:
        raise UnsupportedFormatError(f"Unsupported file format '{ext or 'none'}'.")

    check_extracted_text_limit(content, filename, max_chars=max_extracted_chars)
    return content


class _BaseFileLoader(BaseDocumentLoader):
    def __init__(self, max_file_size_bytes: int | None = None) -> None:
        self.max_file_size_bytes = (
            max_file_size_bytes if max_file_size_bytes is not None else settings.max_file_size_bytes
        )

    def load(self, file_path: Path) -> LoadedDocument:
        extension, size_bytes = _validate_file_for_load(
            file_path, self.supported_extensions, self.max_file_size_bytes
        )
        try:
            raw_bytes = file_path.read_bytes()
        except OSError as exc:
            raise DocumentReadError(f"Failed to read file '{file_path.name}'.") from exc

        content = extract_text_from_bytes(raw_bytes, extension, file_path.name)
        if not content.strip():
            raise EmptyDocumentError(f"Document '{file_path.name}' contains only whitespace.")
        return LoadedDocument(
            source_file=file_path.name,
            file_extension=extension,
            content=content,
            size_bytes=size_bytes,
        )


class TextDocumentLoader(_BaseFileLoader):
    """Loader for plain UTF-8 text (.txt) documents."""

    supported_extensions = (".txt",)


class MarkdownDocumentLoader(_BaseFileLoader):
    """Loader for Markdown (.md) documents preserving heading markers."""

    supported_extensions = (".md",)


class HtmlDocumentLoader(_BaseFileLoader):
    """Loader for HTML (.html/.htm) documents stripping executable scripts & styles."""

    supported_extensions = (".html", ".htm")


class CsvDocumentLoader(_BaseFileLoader):
    """Loader for UTF-8 CSV (.csv) documents preserving header & row structure."""

    supported_extensions = (".csv",)


class PdfDocumentLoader(_BaseFileLoader):
    """Loader for text-based PDF (.pdf) documents with signature & page-limit guards."""

    supported_extensions = (".pdf",)


class DocxDocumentLoader(_BaseFileLoader):
    """Loader for Word (.docx) documents with zip-bomb guard, headings, and tables."""

    supported_extensions = (".docx",)


class XlsxDocumentLoader(_BaseFileLoader):
    """Loader for Excel (.xlsx) workbooks with zip-bomb guard and sheet/table preservation."""

    supported_extensions = (".xlsx",)


class DocumentLoaderFactory:
    """Registry mapping file extensions to concrete document loader instances."""

    def __init__(self, loaders: list[BaseDocumentLoader] | None = None) -> None:
        self._loaders: dict[str, BaseDocumentLoader] = {}
        for loader in loaders or [TextDocumentLoader()]:
            self.register(loader)

    @classmethod
    def with_office_formats(cls, max_file_size_bytes: int | None = None) -> "DocumentLoaderFactory":
        """Create a factory supporting .txt, .md, .html, .htm, .csv, .pdf, .docx, and .xlsx."""
        return cls(
            loaders=[
                TextDocumentLoader(max_file_size_bytes=max_file_size_bytes),
                MarkdownDocumentLoader(max_file_size_bytes=max_file_size_bytes),
                HtmlDocumentLoader(max_file_size_bytes=max_file_size_bytes),
                CsvDocumentLoader(max_file_size_bytes=max_file_size_bytes),
                PdfDocumentLoader(max_file_size_bytes=max_file_size_bytes),
                DocxDocumentLoader(max_file_size_bytes=max_file_size_bytes),
                XlsxDocumentLoader(max_file_size_bytes=max_file_size_bytes),
            ]
        )

    def register(self, loader: BaseDocumentLoader) -> None:
        """Register a loader for all of its supported extensions."""
        for ext in loader.supported_extensions:
            self._loaders[ext.lower()] = loader

    def get_loader(self, file_path: Path) -> BaseDocumentLoader:
        """Return the loader matching the file extension or raise UnsupportedFormatError."""
        extension = file_path.suffix.lower()
        loader = self._loaders.get(extension)
        if loader is None:
            supported = ", ".join(sorted(self._loaders.keys()))
            raise UnsupportedFormatError(
                f"Unsupported file format '{extension or 'none'}'. Currently supported: {supported}"
            )
        return loader


def _enforce_allowed_dir(file_path: str | Path, allowed_dir: Path) -> Path:
    """Defense-in-depth boundary check ensuring file_path resolves strictly inside allowed_dir."""
    raw = str(file_path)
    if "\x00" in raw or not raw.strip():
        raise AccessDeniedPathError("Invalid document path.")

    base_dir = allowed_dir.resolve()
    requested = Path(raw)
    candidate = requested.resolve() if requested.is_absolute() else (base_dir / requested).resolve()
    if candidate == base_dir or not candidate.is_relative_to(base_dir):
        raise AccessDeniedPathError("Requested file path is outside the allowed document directory.")
    return candidate


def load_document(
    file_path: str | Path,
    factory: DocumentLoaderFactory | None = None,
    allowed_dir: Path | None = None,
) -> LoadedDocument:
    """Validate and load a document using the appropriate registered loader."""
    path = _enforce_allowed_dir(file_path, allowed_dir) if allowed_dir is not None else Path(file_path)
    if "\x00" in str(path):
        raise AccessDeniedPathError("Invalid document path.")
    if not path.exists():
        raise DocumentNotFoundError(f"Document file not found: {path.name}")
    if not path.is_file():
        raise DocumentReadError(f"Path is not a regular file: {path.name}")

    loader_factory = factory or DocumentLoaderFactory()
    loader = loader_factory.get_loader(path)
    return loader.load(path)
