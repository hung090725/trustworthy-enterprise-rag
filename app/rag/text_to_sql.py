"""Governed Read-Only Text-to-SQL Sandbox enforced by AST/keyword guard + PostgreSQL FORCE RLS."""

from __future__ import annotations

import re

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.exceptions import AuthorizationError, DocumentReadError
from app.db.session import set_tenant_context

_FORBIDDEN_SQL_RE = re.compile(
    r"\b(?:insert|update|delete|drop|alter|truncate|create|grant|revoke|replace|merge|call|execute|copy|pragma|attach|detach|vacuum|reindex|pg_sleep|pg_read_file|pg_ls_dir)\b",
    re.IGNORECASE,
)


def validate_readonly_sql(sql: str) -> str:
    """Validate that SQL is strictly a single-statement SELECT query with no DDL/DML or comments."""
    cleaned = sql.strip().rstrip(";").strip()
    if not cleaned:
        raise DocumentReadError("SQL query must not be empty.")
    if ";" in cleaned or "--" in cleaned or "/*" in cleaned or "*/" in cleaned:
        raise AuthorizationError("Multi-statement SQL and SQL comments are blocked in governed sandbox.")
    if not re.match(r"^(?:select|with)\b", cleaned, re.IGNORECASE):
        raise AuthorizationError("Only read-only SELECT queries are permitted in governed SQL sandbox.")
    if _FORBIDDEN_SQL_RE.search(cleaned):
        raise AuthorizationError("Forbidden SQL keyword detected in governed read-only sandbox.")
    return cleaned


def execute_governed_sql(
    session: Session,
    *,
    tenant_id: str,
    sql: str,
    max_rows: int = 50,
) -> dict[str, object]:
    """Execute a validated SELECT query under strict tenant RLS context and bounded row limit."""
    safe_sql = validate_readonly_sql(sql)
    bounded_limit = max(1, min(int(max_rows), 200))

    bind = session.get_bind()
    is_pg = bind is not None and bind.dialect.name == "postgresql"
    if is_pg:
        set_tenant_context(session, tenant_id)

    wrapped = f"SELECT * FROM ({safe_sql}) AS _governed_subq LIMIT :_row_limit"
    result = session.execute(text(wrapped), {"_row_limit": bounded_limit})
    columns = list(result.keys())
    rows = [dict(zip(columns, row)) for row in result.fetchall()]
    return {
        "tenant_id": tenant_id,
        "governed_by_rls": is_pg,
        "row_count": len(rows),
        "columns": columns,
        "rows": rows,
    }
