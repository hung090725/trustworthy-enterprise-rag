"""Document loader module with extensible interface for TXT, PDF, and DOCX."""

from abc import ABC, abstractmethod
from dataclasses import dataclass
import io
from pathlib import Path

from docx import Document as DocxFile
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


@dataclass(frozen=True)
class LoadedDocument:
    """Represents a raw loaded document before cleaning."""

    source_file: str
    file_extension: str
    content: str
    size_bytes: int


class BaseDocumentLoader(ABC):
    """Abstract base class for document loaders (TXT, PDF, DOCX)."""

    supported_extensions: tuple[str, ...] = ()

    @abstractmethod
    def load(self, file_path: Path) -> LoadedDocument:
        """Load and validate a document from disk."""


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


def extract_text_from_bytes(raw_bytes: bytes, extension: str, filename: str) -> str:
    """Extract UTF-8 text from uploaded/in-memory .txt, .pdf, or .docx bytes."""
    ext = extension.lower()
    if ext == ".txt":
        try:
            return raw_bytes.decode("utf-8-sig")
        except UnicodeDecodeError as exc:
            raise DocumentReadError(f"Failed to decode '{filename}' as valid UTF-8 text.") from exc

    if ext == ".pdf":
        try:
            reader = PdfReader(io.BytesIO(raw_bytes))
            pages = [page.extract_text() or "" for page in reader.pages]
        except Exception as exc:
            raise DocumentReadError(f"Failed to parse PDF document '{filename}'.") from exc
        content = "\n\n".join(part for part in pages if part.strip())
        if not content.strip():
            raise EmptyDocumentError(f"PDF document '{filename}' contains no extractable text.")
        return content

    if ext == ".docx":
        try:
            doc = DocxFile(io.BytesIO(raw_bytes))
            parts = [p.text for p in doc.paragraphs if p.text.strip()]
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
        return content

    raise UnsupportedFormatError(f"Unsupported file format '{ext or 'none'}'.")


class TextDocumentLoader(BaseDocumentLoader):
    """Loader for plain UTF-8 text (.txt) documents."""

    supported_extensions = (".txt",)

    def __init__(self, max_file_size_bytes: int | None = None) -> None:
        self.max_file_size_bytes = (
            max_file_size_bytes if max_file_size_bytes is not None else settings.max_file_size_bytes
        )

    def load(self, file_path: Path) -> LoadedDocument:
        """Read a .txt file with UTF-8 encoding while validating existence and non-emptiness."""
        extension, size_bytes = _validate_file_for_load(
            file_path, self.supported_extensions, self.max_file_size_bytes
        )
        try:
            content = file_path.read_text(encoding="utf-8-sig")
        except UnicodeDecodeError as exc:
            raise DocumentReadError(
                f"Failed to decode '{file_path.name}' as valid UTF-8 text."
            ) from exc
        except OSError as exc:
            raise DocumentReadError(f"Failed to read file '{file_path.name}'.") from exc

        if not content.strip():
            raise EmptyDocumentError(f"Document '{file_path.name}' contains only whitespace.")

        return LoadedDocument(
            source_file=file_path.name,
            file_extension=extension,
            content=content,
            size_bytes=size_bytes,
        )


class PdfDocumentLoader(BaseDocumentLoader):
    """Loader for text-based PDF (.pdf) documents using pypdf."""

    supported_extensions = (".pdf",)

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
            raise DocumentReadError(f"Failed to read PDF file '{file_path.name}'.") from exc
        content = extract_text_from_bytes(raw_bytes, extension, file_path.name)
        return LoadedDocument(
            source_file=file_path.name,
            file_extension=extension,
            content=content,
            size_bytes=size_bytes,
        )


class DocxDocumentLoader(BaseDocumentLoader):
    """Loader for Word (.docx) documents using python-docx (paragraphs + tables)."""

    supported_extensions = (".docx",)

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
            raise DocumentReadError(f"Failed to read DOCX file '{file_path.name}'.") from exc
        content = extract_text_from_bytes(raw_bytes, extension, file_path.name)
        return LoadedDocument(
            source_file=file_path.name,
            file_extension=extension,
            content=content,
            size_bytes=size_bytes,
        )


class DocumentLoaderFactory:
    """Registry mapping file extensions to concrete document loader instances."""

    def __init__(self, loaders: list[BaseDocumentLoader] | None = None) -> None:
        self._loaders: dict[str, BaseDocumentLoader] = {}
        for loader in loaders or [TextDocumentLoader()]:
            self.register(loader)

    @classmethod
    def with_office_formats(cls, max_file_size_bytes: int | None = None) -> "DocumentLoaderFactory":
        """Create a factory supporting .txt, .pdf, and .docx documents."""
        return cls(
            loaders=[
                TextDocumentLoader(max_file_size_bytes=max_file_size_bytes),
                PdfDocumentLoader(max_file_size_bytes=max_file_size_bytes),
                DocxDocumentLoader(max_file_size_bytes=max_file_size_bytes),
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
