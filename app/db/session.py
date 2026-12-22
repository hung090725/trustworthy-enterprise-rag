"""Database engine, connection pooling, session factory, and health check helpers."""

from collections.abc import Generator
import logging

from sqlalchemy import Engine, NullPool, create_engine, text
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import settings

logger = logging.getLogger(__name__)

_engine: Engine | None = None
_session_factory: sessionmaker[Session] | None = None
_read_engine: Engine | None = None
_read_session_factory: sessionmaker[Session] | None = None


def _build_engine(url: str) -> Engine:
    if settings.db_use_pgbouncer:
        # Transaction pooling in PgBouncer requires NullPool on the SQLAlchemy side
        # and disabled server-side prepared statements in psycopg3.
        return create_engine(
            url,
            poolclass=NullPool,
            connect_args={"prepare_threshold": None},
            future=True,
        )
    return create_engine(
        url,
        pool_pre_ping=True,
        pool_size=settings.db_pool_size,
        max_overflow=settings.db_max_overflow,
        pool_timeout=settings.db_pool_timeout,
        future=True,
    )


def get_engine() -> Engine:
    """Create (lazily) and return the primary SQLAlchemy Engine for PostgreSQL + pgvector."""
    global _engine
    if _engine is None:
        if not settings.database_url:
            raise RuntimeError(
                "DATABASE_URL is not configured. Copy .env.example to .env and configure PostgreSQL."
            )
        _engine = _build_engine(settings.database_url)
    return _engine


def get_read_engine() -> Engine:
    """Return Read Replica engine when DATABASE_READ_URL is set, otherwise primary engine."""
    global _read_engine
    read_url = (settings.database_read_url or "").strip()
    if not read_url:
        return get_engine()
    if _read_engine is None:
        _read_engine = _build_engine(read_url)
    return _read_engine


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


def get_read_session_factory() -> sessionmaker[Session]:
    """Return a lazily initialized sessionmaker bound to the Read Replica (or primary)."""
    global _read_session_factory
    if not (settings.database_read_url or "").strip():
        return get_session_factory()
    if _read_session_factory is None:
        _read_session_factory = sessionmaker(
            bind=get_read_engine(),
            autoflush=False,
            autocommit=False,
            expire_on_commit=False,
        )
    return _read_session_factory


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency yielding a primary DB session and resetting tenant context on close."""
    session = get_session_factory()()
    try:
        yield session
    except Exception:
        session.rollback()
        raise
    finally:
        reset_tenant_context(session)
        session.close()


def get_read_db() -> Generator[Session, None, None]:
    """FastAPI dependency yielding a read-replica DB session for RAG queries."""
    session = get_read_session_factory()()
    try:
        yield session
    finally:
        reset_tenant_context(session)
        session.close()


def set_tenant_context(
    session: Session,
    tenant_id: str,
    *,
    acl_groups: tuple[str, ...] | list[str] = (),
    readonly: bool = False,
) -> None:
    """Bind transaction-local tenant & ACL context (PgBouncer transaction-pooling safe).

    Always uses `set_config(..., true)` (equivalent to `SET LOCAL`), which automatically
    resets at COMMIT/ROLLBACK so pooled backend connections never leak state across tenants.
    Drops to `rag_readonly_user` (SELECT-only, NOBYPASSRLS) for Text-to-SQL or
    `rag_app_user` (NOBYPASSRLS) for standard application queries when those roles exist.
    """
    acl_csv = ",".join(sorted({str(g).strip() for g in acl_groups if str(g).strip()}))
    session.execute(
        text("SELECT set_config('app.current_tenant_id', :tenant_id, true)"),
        {"tenant_id": tenant_id},
    )
    session.execute(
        text("SELECT set_config('app.current_acl_groups', :acl_groups, true)"),
        {"acl_groups": acl_csv},
    )
    bind = session.get_bind()
    if bind is not None and bind.dialect.name == "postgresql":
        target_role = "rag_readonly_user" if readonly else "rag_app_user"
        has_role = session.execute(
            text("SELECT 1 FROM pg_roles WHERE rolname = :role_name"),
            {"role_name": target_role},
        ).scalar_one_or_none()
        if has_role:
            session.execute(text(f"SET LOCAL ROLE {target_role}"))


def reset_tenant_context(session: Session) -> None:
    """Clear app.current_tenant_id, app.current_acl_groups, and reset role before returning connection."""
    bind = session.get_bind()
    if bind is not None and bind.dialect.name == "postgresql":
        try:
            session.execute(text("RESET ROLE"))
            session.execute(text("SELECT set_config('app.current_tenant_id', '', true)"))
            session.execute(text("SELECT set_config('app.current_acl_groups', '', true)"))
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
