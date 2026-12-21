"""Verify PostgreSQL RLS + FORCE ROW LEVEL SECURITY directly at the database layer."""

from pathlib import Path
import sys
import uuid

from sqlalchemy import text

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.db.session import get_engine


def main() -> int:
    engine = get_engine()
    with engine.connect() as conn:
        force_rls_count = conn.execute(
            text(
                "SELECT count(*) FROM pg_class c "
                "JOIN pg_namespace n ON n.oid = c.relnamespace "
                "WHERE n.nspname = 'public' AND c.relkind = 'r' "
                "AND c.relrowsecurity AND c.relforcerowsecurity"
            )
        ).scalar()

        abc_tid = conn.execute(
            text("SELECT id FROM tenants WHERE slug = 'abc-corp'")
        ).scalar()
        if abc_tid is None:
            print("No abc-corp tenant found.")
            return 1
        conn.commit()

    with engine.begin() as conn:
        conn.execute(text("SET LOCAL ROLE rag_app_user"))
        conn.execute(
            text("SELECT set_config('app.current_tenant_id', :tid, true)"),
            {"tid": str(uuid.uuid4())},
        )
        other_tenant_docs = conn.execute(text("SELECT count(*) FROM documents")).scalar()
        other_tenant_chunks = conn.execute(text("SELECT count(*) FROM document_chunks")).scalar()
        other_tenant_users = conn.execute(text("SELECT count(*) FROM users")).scalar()
        other_tenant_audits = conn.execute(text("SELECT count(*) FROM audit_logs")).scalar()
        other_tenant_convs = conn.execute(text("SELECT count(*) FROM conversations")).scalar()
        other_tenant_jobs = conn.execute(text("SELECT count(*) FROM ingestion_jobs")).scalar()

    with engine.begin() as conn:
        conn.execute(text("SET LOCAL ROLE rag_app_user"))
        conn.execute(
            text("SELECT set_config('app.current_tenant_id', :tid, true)"),
            {"tid": str(abc_tid)},
        )
        own_tenant_docs = conn.execute(text("SELECT count(*) FROM documents")).scalar()
        own_tenant_chunks = conn.execute(text("SELECT count(*) FROM document_chunks")).scalar()

    print(
        f"FORCE_RLS_TABLES={force_rls_count} | "
        f"OTHER_TENANT(docs={other_tenant_docs}, chunks={other_tenant_chunks}, "
        f"users={other_tenant_users}, audits={other_tenant_audits}, "
        f"convs={other_tenant_convs}, jobs={other_tenant_jobs}) | "
        f"OWN_TENANT(docs={own_tenant_docs}, chunks={own_tenant_chunks})"
    )
    if (
        other_tenant_docs != 0
        or other_tenant_chunks != 0
        or other_tenant_users != 0
        or other_tenant_audits != 0
        or other_tenant_convs != 0
        or other_tenant_jobs != 0
        or own_tenant_docs == 0
    ):
        print("RLS ISOLATION CHECK FAILED")
        return 1
    print("RLS ISOLATION CHECK: PASSED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
