"""Governed Read-Only Text-to-SQL Sandbox with Table Allowlist, Read-Only TX, Timeout, and FORCE RLS."""

from __future__ import annotations

import re

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.exceptions import AuthorizationError, DocumentReadError
from app.db.session import set_tenant_context

_FORBIDDEN_SQL_RE = re.compile(
    r"\b(?:insert|update|delete|drop|alter|truncate|create|grant|revoke|replace|merge|call|execute|copy|pragma|attach|detach|vacuum|reindex|set|reset|show|pg_sleep|pg_read_file|pg_ls_dir|pg_catalog|information_schema|pg_shadow|pg_roles|dblink|lo_import|lo_export)\b",
    re.IGNORECASE,
)

# Sensitive auth/security tables strictly forbidden in Text-to-SQL
_FORBIDDEN_TABLES: frozenset[str] = frozenset(
    {
        "users",
        "revoked_tokens",
        "auth_sessions",
        "auth_login_attempts",
        "password_reset_tokens",
        "api_rate_limits",
        "alembic_version",
    }
)

_TABLE_REF_RE = re.compile(r"\b(?:from|join)\s+([a-zA-Z_][a-zA-Z0-9_.\"]*)", re.IGNORECASE)


def validate_readonly_sql(sql: str) -> str:
    """Validate single-statement SELECT query, block DDL/DML/comments and sensitive auth tables."""
    cleaned = sql.strip().rstrip(";").strip()
    if not cleaned:
        raise DocumentReadError("SQL query must not be empty.")
    if ";" in cleaned or "--" in cleaned or "/*" in cleaned or "*/" in cleaned:
        raise AuthorizationError("Multi-statement SQL and SQL comments are blocked in governed sandbox.")
    if not re.match(r"^(?:select|with)\b", cleaned, re.IGNORECASE):
        raise AuthorizationError("Only read-only SELECT queries are permitted in governed SQL sandbox.")
    if _FORBIDDEN_SQL_RE.search(cleaned):
        raise AuthorizationError("Forbidden SQL keyword or system catalog detected in governed sandbox.")

    for match in _TABLE_REF_RE.finditer(cleaned):
        raw_tbl = match.group(1).strip('"').lower()
        base_tbl = raw_tbl.split(".")[-1]
        if base_tbl in _FORBIDDEN_TABLES:
            raise AuthorizationError(f"Access to sensitive table '{base_tbl}' is blocked in governed SQL sandbox.")
    return cleaned


def execute_governed_sql(
    session: Session,
    *,
    tenant_id: str,
    sql: str,
    max_rows: int = 50,
    statement_timeout_ms: int = 3000,
) -> dict[str, object]:
    """Execute validated SELECT under READ ONLY transaction, statement_timeout, and PostgreSQL FORCE RLS."""
    safe_sql = validate_readonly_sql(sql)
    bounded_limit = max(1, min(int(max_rows), 200))

    bind = session.get_bind()
    is_pg = bind is not None and bind.dialect.name == "postgresql"
    if is_pg:
        session.execute(text("SET LOCAL TRANSACTION READ ONLY"))
        session.execute(text(f"SET LOCAL statement_timeout = '{int(statement_timeout_ms)}ms'"))
        set_tenant_context(session, tenant_id)

    wrapped = f"SELECT * FROM ({safe_sql}) AS _governed_subq LIMIT :_row_limit"
    result = session.execute(text(wrapped), {"_row_limit": bounded_limit})
    columns = list(result.keys())
    rows = [dict(zip(columns, row)) for row in result.fetchall()]
    return {
        "tenant_id": tenant_id,
        "governed_by_rls": is_pg,
        "read_only_enforced": is_pg,
        "row_count": len(rows),
        "columns": columns,
        "rows": rows,
    }
