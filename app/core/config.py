"""Application configuration loaded from environment variables."""

from dataclasses import dataclass
import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent.parent
try:
    load_dotenv(BASE_DIR / ".env")
except PermissionError:
    # Restricted sandboxes block reading .env; fall back cleanly to process env / defaults.
    pass


def _parse_int_env(name: str, default: int) -> int:
    """Parse an integer environment variable safely with fallback."""
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        return int(raw)
    except ValueError as exc:
        raise ValueError(f"Environment variable {name} must be an integer, got: {raw!r}") from exc


def _parse_float_env(name: str, default: float) -> float:
    """Parse a float environment variable safely with fallback."""
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        return float(raw)
    except ValueError as exc:
        raise ValueError(f"Environment variable {name} must be a float, got: {raw!r}") from exc


def _parse_bool_env(name: str, default: bool) -> bool:
    """Parse a boolean environment variable safely."""
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return default
    normalized = raw.strip().lower()
    if normalized in {"1", "true", "yes", "on"}:
        return True
    if normalized in {"0", "false", "no", "off"}:
        return False
    raise ValueError(f"Environment variable {name} must be a boolean, got: {raw!r}")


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
    # PostgreSQL + pgvector
    database_url: str = ""
    db_pool_size: int = 5
    db_max_overflow: int = 10
    db_pool_timeout: int = 30
    # Security / JWT Auth
    auth_enabled: bool = False
    jwt_secret_key: str = ""
    jwt_algorithm: str = "HS256"
    jwt_issuer: str = "trustworthy-enterprise-rag"
    jwt_audience: str = "trustworthy-rag-api"
    jwt_access_token_expire_minutes: int = 60
    # Swappable AI Provider ("gemini" default Free API, or "ollama" local/on-prem)
    ai_provider: str = "gemini"
    embedding_provider: str = "gemini"
    embedding_dimension: int = 768
    # Gemini API (google-genai)
    gemini_api_key: str = ""
    gemini_embedding_model: str = "gemini-embedding-001"
    gemini_llm_model: str = "gemini-3.5-flash-lite"
    gemini_max_retries: int = 3
    gemini_retry_base_delay: float = 1.0
    # Local LLM & Embedding (Ollama)
    ollama_base_url: str = "http://127.0.0.1:11434"
    ollama_embedding_model: str = "nomic-embed-text"
    ollama_llm_model: str = "qwen2.5:7b"
    # Enterprise infrastructure & distributed scale settings
    pgvector_hnsw_ef_search: int = 100
    pgvector_hnsw_iterative_scan: str = "relaxed_order"
    pgvector_hnsw_max_scan_tuples: int = 100000
    pgvector_use_halfvec: bool = False
    reranker_provider: str = "auto"
    reranker_endpoint_url: str = ""
    reranker_model: str = "BAAI/bge-reranker-v2-m3"
    reranker_api_key: str = ""
    rrf_dense_weight: float = 0.70
    rrf_lexical_weight: float = 0.30
    database_read_url: str = ""
    db_use_pgbouncer: bool = False
    redis_url: str = ""
    ingestion_queue_backend: str = "local"
    object_storage_backend: str = "local"
    s3_endpoint_url: str = "http://127.0.0.1:9000"
    s3_bucket: str = "trustworthy-rag-uploads"
    s3_region: str = "us-east-1"
    s3_access_key_id: str = ""
    s3_secret_access_key: str = ""
    # Enterprise SSO (Google Workspace & Microsoft Entra ID)
    google_oauth_client_id: str = ""
    google_oauth_client_secret: str = ""
    microsoft_oauth_client_id: str = ""
    microsoft_oauth_client_secret: str = ""
    microsoft_oauth_tenant: str = "common"
    # Any provider exposing the OpenAI-compatible /embeddings and /chat/completions APIs
    openai_compatible_base_url: str = "http://127.0.0.1:1234/v1"
    openai_compatible_api_key: str = ""
    openai_compatible_embedding_model: str = "text-embedding-model"
    openai_compatible_llm_model: str = "chat-model"
    openai_compatible_max_retries: int = 2
    openai_compatible_retry_base_delay: float = 0.5


_VALID_APP_ENVS: frozenset[str] = frozenset({"development", "testing", "staging", "production"})


def _validate_settings(
    default_chunk_size: int,
    default_chunk_overlap: int,
    max_file_size_bytes: int,
    *,
    app_env: str = "development",
    db_pool_size: int = 5,
    db_max_overflow: int = 10,
    db_pool_timeout: int = 30,
    auth_enabled: bool = False,
    jwt_secret_key: str = "",
    jwt_algorithm: str = "HS256",
    jwt_access_token_expire_minutes: int = 60,
    embedding_dimension: int = 768,
    ai_provider: str = "gemini",
    gemini_max_retries: int = 3,
) -> None:
    """Fail fast at startup if core ingestion, database, or security settings are invalid."""
    if default_chunk_size <= 0:
        raise ValueError(f"DEFAULT_CHUNK_SIZE must be > 0, got: {default_chunk_size}")
    if default_chunk_overlap < 0:
        raise ValueError(f"DEFAULT_CHUNK_OVERLAP must be >= 0, got: {default_chunk_overlap}")
    if default_chunk_overlap >= default_chunk_size:
        raise ValueError(
            f"DEFAULT_CHUNK_OVERLAP ({default_chunk_overlap}) must be < DEFAULT_CHUNK_SIZE ({default_chunk_size})"
        )
    if max_file_size_bytes <= 0:
        raise ValueError(f"MAX_FILE_SIZE_BYTES must be > 0, got: {max_file_size_bytes}")
    if db_pool_size <= 0:
        raise ValueError(f"DB_POOL_SIZE must be > 0, got: {db_pool_size}")
    if db_max_overflow < 0:
        raise ValueError(f"DB_MAX_OVERFLOW must be >= 0, got: {db_max_overflow}")
    if db_pool_timeout <= 0:
        raise ValueError(f"DB_POOL_TIMEOUT must be > 0, got: {db_pool_timeout}")
    if embedding_dimension <= 0:
        raise ValueError(f"EMBEDDING_DIMENSION must be > 0, got: {embedding_dimension}")
    if ai_provider not in {"gemini", "ollama", "openai_compatible"}:
        raise ValueError(
            "AI_PROVIDER must be 'gemini', 'ollama', or 'openai_compatible', "
            f"got: {ai_provider!r}"
        )
    if gemini_max_retries < 0:
        raise ValueError(f"GEMINI_MAX_RETRIES must be >= 0, got: {gemini_max_retries}")
    if jwt_access_token_expire_minutes <= 0:
        raise ValueError(
            f"JWT_ACCESS_TOKEN_EXPIRE_MINUTES must be > 0, got: {jwt_access_token_expire_minutes}"
        )
    if jwt_algorithm not in {"HS256", "HS384", "HS512"}:
        raise ValueError(f"Unsupported JWT_ALGORITHM: {jwt_algorithm!r}")
    if auth_enabled and len(jwt_secret_key.strip()) < 32:
        raise ValueError(
            "JWT_SECRET_KEY must be at least 32 characters when AUTH_ENABLED=true."
        )
    if app_env not in _VALID_APP_ENVS:
        raise ValueError(f"APP_ENV must be one of {sorted(_VALID_APP_ENVS)}, got: {app_env!r}")
    if app_env in {"staging", "production"} and not auth_enabled:
        raise ValueError(f"AUTH_ENABLED must be true when APP_ENV={app_env!r}.")


def get_settings() -> Settings:
    """Build and return application settings from environment variables."""
    raw_data_dir = os.getenv("DATA_DIR", "data/mock_documents")
    data_dir = Path(raw_data_dir)
    if not data_dir.is_absolute():
        data_dir = (BASE_DIR / data_dir).resolve()

    default_chunk_size = _parse_int_env("DEFAULT_CHUNK_SIZE", 500)
    default_chunk_overlap = _parse_int_env("DEFAULT_CHUNK_OVERLAP", 100)
    max_file_size_bytes = _parse_int_env("MAX_FILE_SIZE_BYTES", 5 * 1024 * 1024)
    db_pool_size = _parse_int_env("DB_POOL_SIZE", 5)
    db_max_overflow = _parse_int_env("DB_MAX_OVERFLOW", 10)
    db_pool_timeout = _parse_int_env("DB_POOL_TIMEOUT", 30)
    auth_enabled = _parse_bool_env("AUTH_ENABLED", False)
    jwt_secret_key = os.getenv("JWT_SECRET_KEY", "")
    jwt_algorithm = os.getenv("JWT_ALGORITHM", "HS256")
    jwt_access_token_expire_minutes = _parse_int_env("JWT_ACCESS_TOKEN_EXPIRE_MINUTES", 60)
    embedding_dimension = _parse_int_env("EMBEDDING_DIMENSION", 768)
    raw_provider = os.getenv("AI_PROVIDER") or os.getenv("EMBEDDING_PROVIDER") or "gemini"
    ai_provider = raw_provider.strip().lower()
    gemini_max_retries = _parse_int_env("GEMINI_MAX_RETRIES", 3)
    openai_compatible_max_retries = _parse_int_env("OPENAI_COMPAT_MAX_RETRIES", 2)
    raw_delay = os.getenv("GEMINI_RETRY_BASE_DELAY", "1.0").strip()
    try:
        gemini_retry_base_delay = float(raw_delay) if raw_delay else 1.0
    except ValueError as exc:
        raise ValueError(f"GEMINI_RETRY_BASE_DELAY must be a number, got: {raw_delay!r}") from exc
    if gemini_retry_base_delay < 0:
        raise ValueError("GEMINI_RETRY_BASE_DELAY must be >= 0.")
    openai_compatible_retry_base_delay_raw = os.getenv("OPENAI_COMPAT_RETRY_BASE_DELAY", "0.5").strip()
    try:
        openai_compatible_retry_base_delay = (
            float(openai_compatible_retry_base_delay_raw) if openai_compatible_retry_base_delay_raw else 0.5
        )
    except ValueError as exc:
        raise ValueError("OPENAI_COMPAT_RETRY_BASE_DELAY must be a number.") from exc
    if openai_compatible_max_retries < 0 or openai_compatible_retry_base_delay < 0:
        raise ValueError("OpenAI-compatible retry settings must be >= 0.")

    app_env = os.getenv("APP_ENV", "development").strip().lower() or "development"
    _validate_settings(
        default_chunk_size,
        default_chunk_overlap,
        max_file_size_bytes,
        app_env=app_env,
        db_pool_size=db_pool_size,
        db_max_overflow=db_max_overflow,
        db_pool_timeout=db_pool_timeout,
        auth_enabled=auth_enabled,
        jwt_secret_key=jwt_secret_key,
        jwt_algorithm=jwt_algorithm,
        jwt_access_token_expire_minutes=jwt_access_token_expire_minutes,
        embedding_dimension=embedding_dimension,
        ai_provider=ai_provider,
        gemini_max_retries=gemini_max_retries,
    )

    return Settings(
        app_name=os.getenv("APP_NAME", "Trustworthy Enterprise RAG Platform - Ingestion API"),
        app_version=os.getenv("APP_VERSION", "0.2.0"),
        app_env=app_env,
        data_dir=data_dir,
        default_chunk_size=default_chunk_size,
        default_chunk_overlap=default_chunk_overlap,
        max_file_size_bytes=max_file_size_bytes,
        allowed_extensions=_parse_extensions_env("ALLOWED_EXTENSIONS", (".txt",)),
        database_url=os.getenv("DATABASE_URL", "").strip(),
        pgvector_hnsw_ef_search=_parse_int_env("PGVECTOR_HNSW_EF_SEARCH", 100),
        pgvector_hnsw_iterative_scan=(
            os.getenv("PGVECTOR_HNSW_ITERATIVE_SCAN", "relaxed_order").strip().lower() or "relaxed_order"
        ),
        pgvector_hnsw_max_scan_tuples=_parse_int_env("PGVECTOR_HNSW_MAX_SCAN_TUPLES", 100000),
        pgvector_use_halfvec=_parse_bool_env("PGVECTOR_USE_HALFVEC", False),
        reranker_provider=os.getenv("RERANKER_PROVIDER", "auto").strip().lower() or "auto",
        reranker_endpoint_url=os.getenv("RERANKER_ENDPOINT_URL", "").strip(),
        reranker_model=os.getenv("RERANKER_MODEL", "BAAI/bge-reranker-v2-m3").strip(),
        reranker_api_key=os.getenv("RERANKER_API_KEY", "").strip(),
        rrf_dense_weight=_parse_float_env("RRF_DENSE_WEIGHT", 0.70),
        rrf_lexical_weight=_parse_float_env("RRF_LEXICAL_WEIGHT", 0.30),
        database_read_url=os.getenv("DATABASE_READ_URL", "").strip(),
        db_use_pgbouncer=_parse_bool_env("DB_USE_PGBOUNCER", False),
        redis_url=os.getenv("REDIS_URL", "").strip(),
        ingestion_queue_backend=os.getenv("INGESTION_QUEUE_BACKEND", "local").strip().lower() or "local",
        object_storage_backend=os.getenv("OBJECT_STORAGE_BACKEND", "local").strip().lower() or "local",
        s3_endpoint_url=os.getenv("S3_ENDPOINT_URL", "http://127.0.0.1:9000").strip().rstrip("/"),
        s3_bucket=os.getenv("S3_BUCKET", "trustworthy-rag-uploads").strip(),
        s3_region=os.getenv("S3_REGION", "us-east-1").strip(),
        s3_access_key_id=os.getenv("S3_ACCESS_KEY_ID", "").strip(),
        s3_secret_access_key=os.getenv("S3_SECRET_ACCESS_KEY", "").strip(),
        google_oauth_client_id=os.getenv("GOOGLE_OAUTH_CLIENT_ID", "").strip(),
        google_oauth_client_secret=os.getenv("GOOGLE_OAUTH_CLIENT_SECRET", "").strip(),
        microsoft_oauth_client_id=os.getenv("MICROSOFT_OAUTH_CLIENT_ID", "").strip(),
        microsoft_oauth_client_secret=os.getenv("MICROSOFT_OAUTH_CLIENT_SECRET", "").strip(),
        microsoft_oauth_tenant=os.getenv("MICROSOFT_OAUTH_TENANT", "common").strip() or "common",
        db_pool_size=db_pool_size,
        db_max_overflow=db_max_overflow,
        db_pool_timeout=db_pool_timeout,
        auth_enabled=auth_enabled,
        jwt_secret_key=jwt_secret_key,
        jwt_algorithm=jwt_algorithm,
        jwt_issuer=os.getenv("JWT_ISSUER", "trustworthy-enterprise-rag"),
        jwt_audience=os.getenv("JWT_AUDIENCE", "trustworthy-rag-api"),
        jwt_access_token_expire_minutes=jwt_access_token_expire_minutes,
        ai_provider=ai_provider,
        embedding_provider=ai_provider,
        embedding_dimension=embedding_dimension,
        gemini_api_key=os.getenv("GEMINI_API_KEY", "").strip(),
        gemini_embedding_model=os.getenv("GEMINI_EMBEDDING_MODEL", "gemini-embedding-001").strip(),
        gemini_llm_model=os.getenv("GEMINI_LLM_MODEL", "gemini-3.5-flash-lite").strip(),
        gemini_max_retries=gemini_max_retries,
        gemini_retry_base_delay=gemini_retry_base_delay,
        ollama_base_url=os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434").rstrip("/"),
        ollama_embedding_model=os.getenv("OLLAMA_EMBEDDING_MODEL", "nomic-embed-text"),
        ollama_llm_model=os.getenv("OLLAMA_LLM_MODEL", "qwen2.5:7b"),
        openai_compatible_base_url=os.getenv(
            "OPENAI_COMPAT_BASE_URL", "http://127.0.0.1:1234/v1"
        ).strip().rstrip("/"),
        openai_compatible_api_key=os.getenv("OPENAI_COMPAT_API_KEY", "").strip(),
        openai_compatible_embedding_model=os.getenv(
            "OPENAI_COMPAT_EMBEDDING_MODEL", "text-embedding-model"
        ).strip(),
        openai_compatible_llm_model=os.getenv(
            "OPENAI_COMPAT_LLM_MODEL", "chat-model"
        ).strip(),
        openai_compatible_max_retries=openai_compatible_max_retries,
        openai_compatible_retry_base_delay=openai_compatible_retry_base_delay,
    )


settings = get_settings()
