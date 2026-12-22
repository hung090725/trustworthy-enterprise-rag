"""4-Layer 'Zero-Lie' Governed Text-to-SQL Sandbox (OWASP LLM05 Defense).

Layer 1: Semantic Metrics Routing & Role-Based Schema Pruning (Curated v_analytics_* views, sensitive column omission)
Layer 2: Single-Statement SELECT AST/Allowlist Guard + Auto LIMIT 1000 (first-line usability gate; NOT sole boundary)
Layer 3: EXPLAIN (FORMAT JSON) Compile & Cost Gate (blocks full-table scans / runaway plans; max 2 LLM repair retries)
Layer 4: PostgreSQL Execution Boundary (rag_readonly_user NOBYPASSRLS, default_transaction_read_only=on,
         statement_timeout=10s, lock_timeout=2s, SET LOCAL app.current_tenant_id FORCE RLS)
"""

from __future__ import annotations

from dataclasses import dataclass
import json
import re
from typing import Any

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

SENSITIVE_OMITTED_COLUMNS: frozenset[str] = frozenset(
    {
        "hashed_password",
        "password_hash",
        "salary",
        "luong",
        "cccd",
        "national_id",
        "bank_account",
        "stk",
        "api_key",
        "secret",
        "phone",
        "email",
    }
)

_TABLE_REF_RE = re.compile(r"\b(?:from|join)\s+([a-zA-Z_][a-zA-Z0-9_.\"]*)", re.IGNORECASE)
_LIMIT_RE = re.compile(r"\blimit\s+(\d+)\b", re.IGNORECASE)


@dataclass(frozen=True)
class CuratedViewSchema:
    view_name: str
    allowed_roles: tuple[str, ...]
    columns: tuple[str, ...]
    description: str


CURATED_ANALYTICS_VIEWS: tuple[CuratedViewSchema, ...] = (
    CuratedViewSchema(
        view_name="v_analytics_document_inventory",
        allowed_roles=("viewer", "employee", "department_manager", "admin", "tenant_admin", "org_admin", "super_admin"),
        columns=("tenant_id", "department", "classification", "doc_count", "total_chunks", "updated_day"),
        description="Aggregated document & chunk counts per department and classification (no PII).",
    ),
    CuratedViewSchema(
        view_name="v_analytics_rag_usage_daily",
        allowed_roles=("department_manager", "admin", "tenant_admin", "org_admin", "super_admin"),
        columns=("tenant_id", "usage_day", "query_count", "avg_latency_ms", "abstention_rate", "estimated_cost_usd"),
        description="Daily RAG query volume, latency, abstention rate, and token cost per tenant.",
    ),
    CuratedViewSchema(
        view_name="v_analytics_audit_summary",
        allowed_roles=("admin", "tenant_admin", "org_admin", "super_admin"),
        columns=("tenant_id", "event_day", "action", "event_count"),
        description="Aggregated security audit counts without raw actor PII.",
    ),
)

SEMANTIC_METRICS_REGISTRY: dict[str, str] = {
    "document_count_by_department": (
        "SELECT department, SUM(doc_count) AS total_documents "
        "FROM v_analytics_document_inventory GROUP BY department ORDER BY total_documents DESC LIMIT 100"
    ),
    "daily_rag_cost_and_latency": (
        "SELECT usage_day, query_count, avg_latency_ms, estimated_cost_usd "
        "FROM v_analytics_rag_usage_daily ORDER BY usage_day DESC LIMIT 30"
    ),
}


def resolve_semantic_metric(metric_name: str) -> str | None:
    """Layer 1a: Resolve standard KPI questions directly to pre-vetted Semantic Metrics SQL."""
    return SEMANTIC_METRICS_REGISTRY.get(metric_name.strip().lower())


def prune_schema_for_role(role: str) -> list[dict[str, object]]:
    """Layer 1b: Role-Based Schema Pruning & Sensitive Column Omission before LLM prompting."""
    clean_role = (role or "viewer").strip().lower()
    pruned: list[dict[str, object]] = []
    for view in CURATED_ANALYTICS_VIEWS:
        if clean_role not in view.allowed_roles:
            continue
        safe_cols = [c for c in view.columns if c.lower() not in SENSITIVE_OMITTED_COLUMNS]
        pruned.append(
            {
                "view_name": view.view_name,
                "columns": safe_cols,
                "description": view.description,
            }
        )
    return pruned


def validate_readonly_sql(
    sql: str,
    *,
    allowed_tables: set[str] | frozenset[str] | None = None,
    enforce_limit: int | None = None,
) -> str:
    """Layer 2: Single-statement SELECT AST/allowlist gate blocking DDL/DML/comments and sensitive tables.

    Note (ADR): Static/AST parsing (including SQLGlot) is a first-line usability gate, NEVER the sole
    security boundary; PostgreSQL `rag_readonly_user` + `default_transaction_read_only=on` + FORCE RLS
    enforce the true database boundary.
    """
    cleaned = sql.strip().rstrip(";").strip()
    if not cleaned:
        raise DocumentReadError("SQL query must not be empty.")
    if ";" in cleaned or "--" in cleaned or "/*" in cleaned or "*/" in cleaned:
        raise AuthorizationError("Multi-statement SQL and SQL comments are blocked in governed sandbox.")
    if not re.match(r"^(?:select|with)\b", cleaned, re.IGNORECASE):
        raise AuthorizationError("Only read-only SELECT queries are permitted in governed SQL sandbox.")
    if _FORBIDDEN_SQL_RE.search(cleaned):
        raise AuthorizationError("Forbidden SQL keyword or system catalog detected in governed sandbox.")

    # Optional SQLGlot AST check when installed (gracefully skips if optional package absent)
    try:
        import sqlglot  # type: ignore[import-not-found]
        from sqlglot import exp

        parsed = sqlglot.parse(cleaned, read="postgres")
        if len(parsed) != 1 or not isinstance(parsed[0], exp.Select):
            raise AuthorizationError("SQLGlot AST gate permits exactly one SELECT statement.")
    except ImportError:
        pass
    except AuthorizationError:
        raise
    except Exception as exc:
        raise AuthorizationError(f"SQL syntax rejected by AST gate: {type(exc).__name__}") from None

    referenced_tables: list[str] = []
    for match in _TABLE_REF_RE.finditer(cleaned):
        raw_tbl = match.group(1).strip('"').lower()
        base_tbl = raw_tbl.split(".")[-1]
        referenced_tables.append(base_tbl)
        if base_tbl in _FORBIDDEN_TABLES:
            raise AuthorizationError(f"Access to sensitive table '{base_tbl}' is blocked in governed SQL sandbox.")
        if allowed_tables is not None and base_tbl not in allowed_tables:
            raise AuthorizationError(f"Table '{base_tbl}' is not in the role's curated view allowlist.")

    # Reject explicit selection of sensitive PII/secret column names
    for col in SENSITIVE_OMITTED_COLUMNS:
        if re.search(rf"\b{re.escape(col)}\b", cleaned, re.IGNORECASE):
            raise AuthorizationError(f"Access to sensitive column '{col}' is blocked in governed SQL sandbox.")

    if enforce_limit is not None and enforce_limit > 0:
        max_lim = min(int(enforce_limit), 1000)
        if not _LIMIT_RE.search(cleaned):
            cleaned = f"{cleaned} LIMIT {max_lim}"
    return cleaned


def evaluate_explain_plan_cost(
    explain_json: list[dict[str, Any]] | dict[str, Any],
    *,
    max_total_cost: float = 10_000.0,
    max_plan_rows: int = 100_000,
) -> dict[str, object]:
    """Layer 3: Inspect PostgreSQL EXPLAIN (FORMAT JSON) plan and block runaway/full-scan queries."""
    root = explain_json[0] if isinstance(explain_json, list) and explain_json else explain_json
    plan = root.get("Plan", {}) if isinstance(root, dict) else {}
    total_cost = float(plan.get("Total Cost", 0.0))
    plan_rows = int(plan.get("Plan Rows", 0))
    node_type = str(plan.get("Node Type", "unknown"))

    rejected_reasons: list[str] = []
    if total_cost > max_total_cost:
        rejected_reasons.append(f"total_cost({total_cost:.1f}) > max({max_total_cost:.1f})")
    if plan_rows > max_plan_rows:
        rejected_reasons.append(f"plan_rows({plan_rows}) > max({max_plan_rows})")
    if node_type == "Seq Scan" and plan_rows > 10_000:
        rejected_reasons.append(f"expensive_seq_scan(rows={plan_rows})")

    return {
        "approved": len(rejected_reasons) == 0,
        "node_type": node_type,
        "total_cost": total_cost,
        "plan_rows": plan_rows,
        "reasons": rejected_reasons,
    }


def execute_governed_sql(
    session: Session,
    *,
    tenant_id: str,
    sql: str,
    max_rows: int = 50,
    statement_timeout_ms: int = 10_000,
    lock_timeout_ms: int = 2_000,
    allowed_tables: set[str] | frozenset[str] | None = None,
    run_explain_cost_gate: bool = False,
    max_total_cost: float = 10_000.0,
) -> dict[str, object]:
    """Layer 4: Execute validated SELECT under rag_readonly_user, READ ONLY TX, timeouts, and FORCE RLS."""
    original_sql = sql.strip()
    safe_sql = validate_readonly_sql(original_sql, allowed_tables=allowed_tables, enforce_limit=1000)
    bounded_limit = max(1, min(int(max_rows), 1000))

    bind = session.get_bind()
    is_pg = bind is not None and bind.dialect.name == "postgresql"
    explain_audit: dict[str, object] | None = None

    if is_pg:
        session.execute(text("SET LOCAL default_transaction_read_only = on"))
        session.execute(text("SET LOCAL TRANSACTION READ ONLY"))
        session.execute(text(f"SET LOCAL statement_timeout = '{int(statement_timeout_ms)}ms'"))
        session.execute(text(f"SET LOCAL lock_timeout = '{int(lock_timeout_ms)}ms'"))
        set_tenant_context(session, tenant_id, readonly=True)

        if run_explain_cost_gate:
            raw_explain = session.execute(text(f"EXPLAIN (FORMAT JSON) {safe_sql}")).scalar_one()
            plan_obj = json.loads(raw_explain) if isinstance(raw_explain, str) else raw_explain
            explain_audit = evaluate_explain_plan_cost(plan_obj, max_total_cost=max_total_cost)
            if not explain_audit["approved"]:
                raise AuthorizationError(
                    f"Query blocked by EXPLAIN cost gate: {', '.join(explain_audit['reasons'])}"
                )

    wrapped = f"SELECT * FROM ({safe_sql}) AS _governed_subq LIMIT :_row_limit"
    result = session.execute(text(wrapped), {"_row_limit": bounded_limit})
    columns = list(result.keys())
    rows = [dict(zip(columns, row)) for row in result.fetchall()]
    return {
        "tenant_id": tenant_id,
        "original_sql": original_sql,
        "validated_sql": safe_sql,
        "explain_audit": explain_audit,
        "governed_by_rls": is_pg,
        "read_only_enforced": is_pg,
        "row_count": len(rows),
        "columns": columns,
        "rows": rows,
    }
