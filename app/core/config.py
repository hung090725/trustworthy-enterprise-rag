"""Application configuration loaded from environment variables."""

from dataclasses import dataclass
import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent.parent
load_dotenv(BASE_DIR / ".env")


def _parse_int_env(name: str, default: int) -> int:
    """Parse an integer environment variable safely with fallback."""
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        return int(raw)
    except ValueError as exc:
        raise ValueError(f"Environment variable {name} must be an integer, got: {raw!r}") from exc


def _parse_extensions_env(name: str, default: tuple[str, ...]) -> tuple[str, ...]:
    """Parse comma-separated file extensions into lowercase dotted tuple."""
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return default
    extensions = []
    for item in raw.split(","):
        cleaned = item.strip().lower()
        if not cleaned:
            continue
        if not cleaned.startswith("."):
            cleaned = f".{cleaned}"
        extensions.append(cleaned)
    return tuple(extensions) if extensions else default


@dataclass(frozen=True)
class Settings:
    """Immutable application settings."""

    app_name: str
    app_version: str
    app_env: str
    data_dir: Path
    default_chunk_size: int
    default_chunk_overlap: int
    max_file_size_bytes: int
    allowed_extensions: tuple[str, ...]


def get_settings() -> Settings:
    """Build and return application settings from environment variables."""
    raw_data_dir = os.getenv("DATA_DIR", "data/mock_documents")
    data_dir = Path(raw_data_dir)
    if not data_dir.is_absolute():
        data_dir = (BASE_DIR / data_dir).resolve()

    return Settings(
        app_name=os.getenv("APP_NAME", "Trustworthy Enterprise RAG Platform - Ingestion API"),
        app_version=os.getenv("APP_VERSION", "0.1.0"),
        app_env=os.getenv("APP_ENV", "development"),
        data_dir=data_dir,
        default_chunk_size=_parse_int_env("DEFAULT_CHUNK_SIZE", 500),
        default_chunk_overlap=_parse_int_env("DEFAULT_CHUNK_OVERLAP", 100),
        max_file_size_bytes=_parse_int_env("MAX_FILE_SIZE_BYTES", 5 * 1024 * 1024),
        allowed_extensions=_parse_extensions_env("ALLOWED_EXTENSIONS", (".txt",)),
    )


settings = get_settings()
