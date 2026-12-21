"""Database engine, connection pooling, session factory, and health check helpers."""

from collections.abc import Generator
import logging

from sqlalchemy import Engine, create_engine, text
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import settings

logger = logging.getLogger(__name__)

_engine: Engine | None = None
_session_factory: sessionmaker[Session] | None = None


def get_engine() -> Engine:
    """Create (lazily) and return the SQLAlchemy Engine for PostgreSQL + pgvector."""
    global _engine
    if _engine is None:
        if not settings.database_url:
            raise RuntimeError(
                "DATABASE_URL is not configured. Copy .env.example to .env and configure PostgreSQL."
            )
        _engine = create_engine(
            settings.database_url,
            pool_pre_ping=True,
            pool_size=settings.db_pool_size,
            max_overflow=settings.db_max_overflow,
            pool_timeout=settings.db_pool_timeout,
            future=True,
        )
    return _engine


def get_session_factory() -> sessionmaker[Session]:
    """Return a lazily initialized SQLAlchemy sessionmaker."""
    global _session_factory
    if _session_factory is None:
        _session_factory = sessionmaker(
            bind=get_engine(),
            autoflush=False,
            autocommit=False,
            expire_on_commit=False,
        )
    return _session_factory


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency yielding a database session and resetting tenant context on close."""
    session = get_session_factory()()
    try:
        yield session
    except Exception:
        session.rollback()
        raise
    finally:
        reset_tenant_context(session)
        session.close()


def set_tenant_context(session: Session, tenant_id: str) -> None:
    """Bind tenant ID and drop to NOBYPASSRLS role rag_app_user (if present) for strict DB RLS."""
    session.execute(
        text("SELECT set_config('app.current_tenant_id', :tenant_id, true)"),
        {"tenant_id": tenant_id},
    )
    bind = session.get_bind()
    if bind is not None and bind.dialect.name == "postgresql":
        has_app_role = session.execute(
            text("SELECT 1 FROM pg_roles WHERE rolname = 'rag_app_user'")
        ).scalar_one_or_none()
        if has_app_role:
            session.execute(text("SET LOCAL ROLE rag_app_user"))


def reset_tenant_context(session: Session) -> None:
    """Clear app.current_tenant_id and reset role before returning a pooled PostgreSQL connection."""
    bind = session.get_bind()
    if bind is not None and bind.dialect.name == "postgresql":
        try:
            session.execute(text("RESET ROLE"))
            session.execute(text("SELECT set_config('app.current_tenant_id', '', true)"))
        except Exception:
            pass


def check_database_health() -> dict[str, object]:
    """Check PostgreSQL connectivity and pgvector extension availability."""
    if not settings.database_url:
        return {"configured": False, "reachable": False, "pgvector": False}

    try:
        engine = get_engine()
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
            vector_ext = conn.execute(
                text("SELECT extname FROM pg_extension WHERE extname = 'vector'")
            ).scalar_one_or_none()
        return {
            "configured": True,
            "reachable": True,
            "pgvector": vector_ext == "vector",
        }
    except Exception as exc:
        logger.warning("Database health check failed: %s", type(exc).__name__)
        return {"configured": True, "reachable": False, "pgvector": False}
