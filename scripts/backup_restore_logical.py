"""Lightweight Python logical backup & integrity verification for PostgreSQL (no pg_dump binary required)."""

from datetime import datetime, timezone
import json
from pathlib import Path
import sys

from sqlalchemy import text

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.core.config import settings
from app.db.session import get_engine

_BACKUP_TABLES: tuple[str, ...] = (
    "tenants",
    "departments",
    "users",
    "roles",
    "permissions",
    "documents",
    "document_versions",
    "document_chunks",
    "document_access_grants",
    "ingestion_jobs",
    "conversations",
    "messages",
    "citations",
    "feedback",
    "audit_logs",
)


def inspect_logical_backup_summary() -> dict[str, object]:
    """Verify database connectivity and collect row counts across core enterprise tables."""
    if not settings.database_url:
        raise RuntimeError("DATABASE_URL is not configured.")
    engine = get_engine()
    counts: dict[str, int] = {}
    with engine.connect() as conn:
        for table in _BACKUP_TABLES:
            counts[table] = int(conn.execute(text(f"SELECT count(*) FROM {table}")).scalar() or 0)
    return {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "database_dialect": engine.dialect.name,
        "table_counts": counts,
        "total_rows": sum(counts.values()),
    }


def export_non_sensitive_snapshot(output_path: Path) -> dict[str, object]:
    """Export non-sensitive tenant/document/chunk metadata snapshot (excludes password hashes & tokens)."""
    if not settings.database_url:
        raise RuntimeError("DATABASE_URL is not configured.")
    engine = get_engine()
    with engine.connect() as conn:
        tenants = [
            {"id": str(r[0]), "slug": r[1], "name": r[2]}
            for r in conn.execute(text("SELECT id, slug, name FROM tenants ORDER BY created_at")).all()
        ]
        documents = [
            {
                "id": str(r[0]),
                "tenant_id": str(r[1]),
                "source_file": r[2],
                "classification": r[3],
                "department": r[4],
                "status": r[5],
            }
            for r in conn.execute(
                text(
                    "SELECT id, tenant_id, source_file, classification, department, status "
                    "FROM documents WHERE deleted_at IS NULL ORDER BY created_at"
                )
            ).all()
        ]
    payload = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "tenants": tenants,
        "documents": documents,
    }
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return {"output_file": str(output_path), "tenants": len(tenants), "documents": len(documents)}


if __name__ == "__main__":
    summary = inspect_logical_backup_summary()
    print(json.dumps(summary, ensure_ascii=False))
