"""Permission-aware Backend APIs for Document Management, Jobs, Users, Roles, Orgs, Audit Logs & Settings."""

import uuid

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.core.config import settings
from app.core.exceptions import AuthorizationError, DocumentNotFoundError, DocumentReadError
from app.core.security import VALID_ROLES, AuthenticatedUser, can_access_document, hash_password, require_roles
from app.db.models import AuditLog, Citation, Conversation, Document, DocumentAccessGrant, DocumentChunk, Feedback, IngestionJob, Message, Tenant, User
from app.db.session import get_session_factory
from app.evaluation.metrics import build_mock_corpus_candidates
from app.rag.service import DEMO_TENANT_ID, resolve_request_user

router = APIRouter(prefix="/api/v1/admin", tags=["Enterprise Portal"])

_ROLE_MATRIX: tuple[dict[str, object], ...] = (
    {"role": "super_admin", "scope": "tenant", "permissions": ["* (all within tenant)"]},
    {"role": "org_admin", "scope": "tenant", "permissions": ["documents:*", "users:read", "audit:read", "eval:run"]},
    {"role": "department_manager", "scope": "department", "permissions": ["documents:read_dept", "rag:ask", "upload"]},
    {"role": "employee", "scope": "tenant_internal", "permissions": ["documents:read_public_internal", "rag:ask", "upload"]},
    {"role": "viewer", "scope": "tenant_internal", "permissions": ["documents:read_public_internal", "rag:ask"]},
    {"role": "auditor", "scope": "compliance", "permissions": ["audit:read", "eval:read", "metrics:read"]},
)

_ADMIN_ONLY_ROLES = frozenset({"super_admin", "org_admin", "admin"})
_AUDIT_ROLES = frozenset({"super_admin", "org_admin", "admin", "auditor"})


def _require_admin_if_auth_enabled(user: AuthenticatedUser, allowed_roles: frozenset[str]) -> None:
    if settings.auth_enabled and user.role not in allowed_roles:
        raise AuthorizationError("You do not have permission to access this management resource.")


def _resolve_db_tenant(session, user: AuthenticatedUser) -> Tenant | None:
    try:
        tid = uuid.UUID(user.tenant_id)
        t = session.execute(select(Tenant).where(Tenant.id == tid)).scalar_one_or_none()
        if t is not None:
            return t
    except ValueError:
        pass
    slug = "abc-corp" if user.tenant_id in {DEMO_TENANT_ID, ""} else user.tenant_id
    return session.execute(select(Tenant).where(Tenant.slug == slug)).scalar_one_or_none()


@router.get("/documents", summary="List authorized documents with search and pagination")
def list_authorized_documents(
    q: str = Query(default="", max_length=120),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=50),
    user: AuthenticatedUser = Depends(resolve_request_user),
) -> dict[str, object]:
    """Return ONLY documents the caller is authorized to read (never exposes unauthorized docs)."""
    query_lower = q.strip().lower()
    items: list[dict[str, object]] = []

    if settings.database_url:
        SessionLocal = get_session_factory()
        with SessionLocal() as session:
            tenant = _resolve_db_tenant(session, user)
            if tenant is not None:
                docs = session.execute(
                    select(Document).where(Document.tenant_id == tenant.id, Document.deleted_at.is_(None))
                ).scalars().all()
                for doc in docs:
                    grants = [(g.subject_type, g.subject_value, g.permission) for g in doc.access_grants]
                    if not can_access_document(
                        user,
                        document_tenant_id=str(doc.tenant_id),
                        document_classification=doc.classification,
                        document_department=doc.department,
                        grants=grants,
                    ):
                        continue
                    if query_lower and query_lower not in doc.source_file.lower():
                        continue
                    items.append(
                        {
                            "id": str(doc.id),
                            "source_file": doc.source_file,
                            "classification": doc.classification,
                            "department": doc.department,
                            "status": doc.status,
                            "version": doc.current_version_no,
                            "char_count": doc.cleaned_char_count,
                        }
                    )
    else:
        seen: set[str] = set()
        for c in build_mock_corpus_candidates(settings.data_dir, tenant_id=DEMO_TENANT_ID):
            if c.source_file in seen:
                continue
            seen.add(c.source_file)
            if not can_access_document(
                user,
                document_tenant_id=c.tenant_id,
                document_classification=c.classification,
                document_department=c.department,
            ):
                continue
            if query_lower and query_lower not in c.source_file.lower():
                continue
            items.append(
                {
                    "id": c.document_id,
                    "source_file": c.source_file,
                    "classification": c.classification,
                    "department": c.department,
                    "status": "in_memory",
                    "version": 1,
                    "char_count": len(c.content),
                }
            )

    total = len(items)
    start = (page - 1) * page_size
    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "items": items[start : start + page_size],
    }


@router.get("/documents/{doc_id}", summary="Get authorized document detail and chunk previews")
def get_document_detail(
    doc_id: str,
    user: AuthenticatedUser = Depends(resolve_request_user),
) -> dict[str, object]:
    """Return document metadata and chunks only if caller passes backend RBAC."""
    if settings.database_url:
        try:
            did = uuid.UUID(doc_id)
        except ValueError as exc:
            raise DocumentNotFoundError("Document not found.") from exc
        SessionLocal = get_session_factory()
        with SessionLocal() as session:
            tenant = _resolve_db_tenant(session, user)
            if tenant is None:
                raise DocumentNotFoundError("Document not found.")
            doc = session.execute(
                select(Document).where(
                    Document.id == did,
                    Document.tenant_id == tenant.id,
                    Document.deleted_at.is_(None),
                )
            ).scalar_one_or_none()
            if doc is None:
                raise DocumentNotFoundError("Document not found.")
            grants = [(g.subject_type, g.subject_value, g.permission) for g in doc.access_grants]
            if not can_access_document(
                user,
                document_tenant_id=str(doc.tenant_id),
                document_classification=doc.classification,
                document_department=doc.department,
                grants=grants,
            ):
                raise AuthorizationError("Access denied to this document.")
            chunks = session.execute(
                select(DocumentChunk)
                .where(DocumentChunk.document_id == doc.id)
                .order_by(DocumentChunk.chunk_index)
            ).scalars().all()
            return {
                "id": str(doc.id),
                "source_file": doc.source_file,
                "classification": doc.classification,
                "department": doc.department,
                "status": doc.status,
                "chunks": [
                    {
                        "chunk_index": ch.chunk_index,
                        "start_position": ch.start_position,
                        "end_position": ch.end_position,
                        "content": ch.content,
                    }
                    for ch in chunks
                ],
            }

    chunks = [
        c
        for c in build_mock_corpus_candidates(settings.data_dir, tenant_id=DEMO_TENANT_ID)
        if c.document_id == doc_id
        and can_access_document(
            user,
            document_tenant_id=c.tenant_id,
            document_classification=c.classification,
            document_department=c.department,
        )
    ]
    if not chunks:
        raise DocumentNotFoundError("Document not found.")
    return {
        "id": doc_id,
        "source_file": chunks[0].source_file,
        "classification": chunks[0].classification,
        "department": chunks[0].department,
        "status": "in_memory",
        "chunks": [
            {
                "chunk_index": c.chunk_index,
                "start_position": c.start_position,
                "end_position": c.end_position,
                "content": c.content,
            }
            for c in chunks
        ],
    }


@router.get("/jobs", summary="List ingestion job statuses for current tenant")
def list_ingestion_jobs(user: AuthenticatedUser = Depends(resolve_request_user)) -> dict[str, object]:
    _require_admin_if_auth_enabled(user, _ADMIN_ONLY_ROLES)
    if not settings.database_url:
        return {"items": []}
    SessionLocal = get_session_factory()
    with SessionLocal() as session:
        tenant = _resolve_db_tenant(session, user)
        if tenant is None:
            return {"items": []}
        rows = session.execute(
            select(IngestionJob)
            .where(IngestionJob.tenant_id == tenant.id)
            .order_by(IngestionJob.created_at.desc())
            .limit(25)
        ).scalars().all()
        return {
            "items": [
                {
                    "id": str(r.id),
                    "source_file": r.source_file,
                    "status": r.status,
                    "total_chunks": r.total_chunks,
                    "created_at": r.created_at.isoformat() if r.created_at else None,
                }
                for r in rows
            ]
        }


@router.get("/users", summary="List non-sensitive user accounts in tenant")
def list_users(user: AuthenticatedUser = Depends(resolve_request_user)) -> dict[str, object]:
    _require_admin_if_auth_enabled(user, _ADMIN_ONLY_ROLES)
    if not settings.database_url:
        return {"items": []}
    SessionLocal = get_session_factory()
    with SessionLocal() as session:
        tenant = _resolve_db_tenant(session, user)
        if tenant is None:
            return {"items": []}
        rows = session.execute(
            select(User).where(User.tenant_id == tenant.id, User.deleted_at.is_(None))
        ).scalars().all()
        return {
            "items": [
                {
                    "id": str(u.id),
                    "email": u.email,
                    "full_name": u.full_name,
                    "role": u.role,
                    "department": u.department,
                    "is_active": u.is_active,
                }
                for u in rows
            ]
        }


class CreateUserRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=255)
    full_name: str = Field(..., min_length=1, max_length=150)
    password: str = Field(..., min_length=8, max_length=256)
    role: str = Field(default="viewer")
    department: str | None = Field(default=None, max_length=100)


class UpdateUserRequest(BaseModel):
    is_active: bool | None = None
    role: str | None = None
    department: str | None = Field(default=None, max_length=100)


class CreateDocumentGrantRequest(BaseModel):
    subject_type: str = Field(..., pattern=r"^(role|user|department)$")
    subject_value: str = Field(..., min_length=1, max_length=255)
    permission: str = Field(default="read", pattern=r"^(read|write|admin)$")


@router.post("/users", summary="Create a tenant-scoped enterprise user account")
def create_user(
    payload: CreateUserRequest,
    user: AuthenticatedUser = Depends(resolve_request_user),
) -> dict[str, object]:
    _require_admin_if_auth_enabled(user, _ADMIN_ONLY_ROLES)
    if not settings.database_url:
        raise DocumentReadError("DATABASE_URL is not configured.")
    clean_role = payload.role.strip().lower()
    if clean_role not in VALID_ROLES:
        raise DocumentReadError(f"Invalid role: {payload.role!r}")
    clean_email = payload.email.strip().lower()
    clean_dept = payload.department.strip().lower() if payload.department and payload.department.strip() else None

    SessionLocal = get_session_factory()
    with SessionLocal() as session:
        tenant = _resolve_db_tenant(session, user)
        if tenant is None:
            raise DocumentReadError("Active tenant does not exist.")
        existing = session.execute(
            select(User).where(User.tenant_id == tenant.id, User.email == clean_email)
        ).scalar_one_or_none()
        if existing is not None:
            raise DocumentReadError(f"User '{clean_email}' already exists in this tenant.")
        new_user = User(
            id=uuid.uuid4(),
            tenant_id=tenant.id,
            email=clean_email,
            full_name=payload.full_name.strip(),
            role=clean_role,
            department=clean_dept,
            hashed_password=hash_password(payload.password),
            is_active=True,
        )
        session.add(new_user)
        session.add(
            AuditLog(
                tenant_id=tenant.id,
                action="admin_create_user",
                resource_type="user",
                resource_id=str(new_user.id),
                outcome="allow",
                request_id="admin-api",
            )
        )
        session.commit()
        return {
            "id": str(new_user.id),
            "email": new_user.email,
            "full_name": new_user.full_name,
            "role": new_user.role,
            "department": new_user.department,
            "is_active": new_user.is_active,
        }


@router.patch("/users/{target_user_id}", summary="Update user active status, role, or department within tenant")
def update_user(
    target_user_id: str,
    payload: UpdateUserRequest,
    user: AuthenticatedUser = Depends(resolve_request_user),
) -> dict[str, object]:
    _require_admin_if_auth_enabled(user, _ADMIN_ONLY_ROLES)
    if not settings.database_url:
        raise DocumentReadError("DATABASE_URL is not configured.")
    try:
        uid = uuid.UUID(target_user_id)
    except ValueError as exc:
        raise DocumentNotFoundError("User not found.") from exc

    SessionLocal = get_session_factory()
    with SessionLocal() as session:
        tenant = _resolve_db_tenant(session, user)
        if tenant is None:
            raise DocumentNotFoundError("User not found.")
        target = session.execute(
            select(User).where(User.id == uid, User.tenant_id == tenant.id, User.deleted_at.is_(None))
        ).scalar_one_or_none()
        if target is None:
            raise DocumentNotFoundError("User not found.")
        if payload.is_active is not None:
            target.is_active = payload.is_active
        if payload.role is not None:
            r = payload.role.strip().lower()
            if r not in VALID_ROLES:
                raise DocumentReadError(f"Invalid role: {payload.role!r}")
            target.role = r
        if payload.department is not None:
            target.department = payload.department.strip().lower() or None
        session.add(
            AuditLog(
                tenant_id=tenant.id,
                action="admin_update_user",
                resource_type="user",
                resource_id=str(target.id),
                outcome="allow",
                request_id="admin-api",
            )
        )
        session.commit()
        return {
            "id": str(target.id),
            "email": target.email,
            "role": target.role,
            "department": target.department,
            "is_active": target.is_active,
        }


@router.post("/documents/{doc_id}/grants", summary="Grant explicit RBAC access on a document inside tenant")
def add_document_grant(
    doc_id: str,
    payload: CreateDocumentGrantRequest,
    user: AuthenticatedUser = Depends(resolve_request_user),
) -> dict[str, object]:
    _require_admin_if_auth_enabled(user, _ADMIN_ONLY_ROLES)
    if not settings.database_url:
        raise DocumentReadError("DATABASE_URL is not configured.")
    try:
        did = uuid.UUID(doc_id)
    except ValueError as exc:
        raise DocumentNotFoundError("Document not found.") from exc

    SessionLocal = get_session_factory()
    with SessionLocal() as session:
        tenant = _resolve_db_tenant(session, user)
        if tenant is None:
            raise DocumentNotFoundError("Document not found.")
        doc = session.execute(
            select(Document).where(Document.id == did, Document.tenant_id == tenant.id, Document.deleted_at.is_(None))
        ).scalar_one_or_none()
        if doc is None:
            raise DocumentNotFoundError("Document not found.")
        grant = DocumentAccessGrant(
            id=uuid.uuid4(),
            tenant_id=tenant.id,
            document_id=doc.id,
            subject_type=payload.subject_type,
            subject_value=payload.subject_value.strip().lower(),
            permission=payload.permission,
        )
        session.add(grant)
        session.add(
            AuditLog(
                tenant_id=tenant.id,
                action="admin_add_document_grant",
                resource_type="document",
                resource_id=str(doc.id),
                outcome="allow",
                request_id="admin-api",
            )
        )
        session.commit()
        return {
            "grant_id": str(grant.id),
            "document_id": str(doc.id),
            "subject_type": grant.subject_type,
            "subject_value": grant.subject_value,
            "permission": grant.permission,
        }


@router.get("/roles", summary="Return RBAC roles and permissions matrix")
def list_roles() -> dict[str, object]:
    return {"items": list(_ROLE_MATRIX)}


class CreateTenantRequest(BaseModel):
    slug: str = Field(..., min_length=2, max_length=64, pattern=r"^[a-z0-9-]+$")
    name: str = Field(..., min_length=2, max_length=200)


@router.post("/organizations", summary="Provision a new tenant organization (super_admin only)")
def create_organization(
    payload: CreateTenantRequest,
    _user: AuthenticatedUser = Depends(require_roles({"super_admin"})),
) -> dict[str, object]:
    """Create a tenant strictly through administrative provisioning (never via upload)."""
    if not settings.database_url:
        raise DocumentReadError("DATABASE_URL is not configured.")
    SessionLocal = get_session_factory()
    with SessionLocal() as session:
        existing = session.execute(select(Tenant).where(Tenant.slug == payload.slug)).scalar_one_or_none()
        if existing is not None:
            raise DocumentReadError(f"Tenant '{payload.slug}' already exists.")
        tenant = Tenant(id=uuid.uuid4(), slug=payload.slug, name=payload.name.strip())
        session.add(tenant)
        session.commit()
        return {"id": str(tenant.id), "slug": tenant.slug, "name": tenant.name}


@router.get("/organizations", summary="Return active organization / tenant metadata")
def list_organizations(user: AuthenticatedUser = Depends(resolve_request_user)) -> dict[str, object]:
    if not settings.database_url:
        return {"items": [{"slug": "abc-corp", "name": "ABC Corporation (Demo)", "isolation": "tenant_id + RBAC"}]}
    SessionLocal = get_session_factory()
    with SessionLocal() as session:
        tenant = _resolve_db_tenant(session, user)
        if tenant is None:
            return {"items": []}
        return {
            "items": [
                {
                    "id": str(tenant.id),
                    "slug": tenant.slug,
                    "name": tenant.name,
                    "is_active": tenant.is_active,
                    "isolation": "PostgreSQL RLS + tenant_id",
                }
            ]
        }


@router.get("/audit-logs", summary="List tenant-scoped security audit logs with pagination")
def list_audit_logs(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=15, ge=1, le=50),
    user: AuthenticatedUser = Depends(resolve_request_user),
) -> dict[str, object]:
    _require_admin_if_auth_enabled(user, _AUDIT_ROLES)
    if not settings.database_url:
        return {"total": 0, "page": page, "page_size": page_size, "items": []}
    SessionLocal = get_session_factory()
    with SessionLocal() as session:
        tenant = _resolve_db_tenant(session, user)
        if tenant is None:
            return {"total": 0, "page": page, "page_size": page_size, "items": []}
        rows = session.execute(
            select(AuditLog)
            .where(AuditLog.tenant_id == tenant.id)
            .order_by(AuditLog.created_at.desc())
            .limit(100)
        ).scalars().all()
        start = (page - 1) * page_size
        sliced = rows[start : start + page_size]
        return {
            "total": len(rows),
            "page": page,
            "page_size": page_size,
            "items": [
                {
                    "id": str(r.id),
                    "action": r.action,
                    "resource_type": r.resource_type,
                    "resource_id": r.resource_id,
                    "outcome": r.outcome,
                    "request_id": r.request_id,
                    "created_at": r.created_at.isoformat() if r.created_at else None,
                }
                for r in sliced
            ],
        }


@router.get("/settings", summary="Return non-sensitive system configuration")
def get_system_settings(user: AuthenticatedUser = Depends(resolve_request_user)) -> dict[str, object]:
    _require_admin_if_auth_enabled(user, _ADMIN_ONLY_ROLES)
    return {
        "app_name": settings.app_name,
        "app_version": settings.app_version,
        "app_env": settings.app_env,
        "ai_provider": settings.ai_provider,
        "embedding_dimension": settings.embedding_dimension,
        "default_chunk_size": settings.default_chunk_size,
        "default_chunk_overlap": settings.default_chunk_overlap,
        "max_file_size_bytes": settings.max_file_size_bytes,
        "auth_enabled": settings.auth_enabled,
        "database_configured": bool(settings.database_url),
    }


@router.get("/analytics", summary="Return tenant-scoped RAG usage, feedback, and corpus analytics")
def get_admin_analytics(user: AuthenticatedUser = Depends(resolve_request_user)) -> dict[str, object]:
    _require_admin_if_auth_enabled(user, _AUDIT_ROLES)
    if not settings.database_url:
        return {
            "total_documents": 0,
            "total_chunks": 0,
            "total_conversations": 0,
            "total_messages": 0,
            "helpful_feedback": 0,
            "inaccurate_feedback": 0,
        }
    from sqlalchemy import func

    SessionLocal = get_session_factory()
    with SessionLocal() as session:
        tenant = _resolve_db_tenant(session, user)
        if tenant is None:
            return {"total_documents": 0, "total_chunks": 0, "total_conversations": 0, "total_messages": 0, "helpful_feedback": 0, "inaccurate_feedback": 0}
        tid = tenant.id
        docs_count = session.execute(select(func.count()).select_from(Document).where(Document.tenant_id == tid, Document.deleted_at.is_(None))).scalar() or 0
        chunks_count = session.execute(select(func.count()).select_from(DocumentChunk).where(DocumentChunk.tenant_id == tid)).scalar() or 0
        convs_count = session.execute(select(func.count()).select_from(Conversation).where(Conversation.tenant_id == tid)).scalar() or 0
        msgs_count = session.execute(select(func.count()).select_from(Message).where(Message.tenant_id == tid, Message.role == "assistant")).scalar() or 0
        helpful = session.execute(select(func.count()).select_from(Feedback).where(Feedback.tenant_id == tid, Feedback.rating == 1)).scalar() or 0
        inaccurate = session.execute(select(func.count()).select_from(Feedback).where(Feedback.tenant_id == tid, Feedback.rating == -1)).scalar() or 0
        return {
            "total_documents": int(docs_count),
            "total_chunks": int(chunks_count),
            "total_conversations": int(convs_count),
            "total_messages": int(msgs_count),
            "helpful_feedback": int(helpful),
            "inaccurate_feedback": int(inaccurate),
        }


@router.post("/retention/purge", summary="Purge expired security tokens and soft-deleted records beyond retention window")
def purge_expired_data(
    retention_days: int = Query(default=90, ge=1, le=3650),
    user: AuthenticatedUser = Depends(resolve_request_user),
) -> dict[str, object]:
    _require_admin_if_auth_enabled(user, _ADMIN_ONLY_ROLES)
    if not settings.database_url:
        return {"status": "skipped_no_db", "purged": {}}
    from datetime import datetime, timedelta, timezone
    import time as _time
    from sqlalchemy import delete, text

    SessionLocal = get_session_factory()
    now_epoch = int(_time.time())
    cutoff_dt = datetime.now(timezone.utc) - timedelta(days=retention_days)
    with SessionLocal() as session:
        tenant = _resolve_db_tenant(session, user)
        if tenant is None:
            return {"status": "tenant_not_found", "purged": {}}
        purged_docs = session.execute(
            delete(Document).where(
                Document.tenant_id == tenant.id,
                Document.deleted_at.is_not(None),
                Document.deleted_at < cutoff_dt,
            )
        ).rowcount or 0
        purged_sessions = 0
        try:
            purged_sessions = session.execute(
                text("DELETE FROM auth_sessions WHERE tenant_id = :tid AND expires_at <= :now"),
                {"tid": str(tenant.id), "now": now_epoch},
            ).rowcount or 0
        except Exception:
            pass
        session.add(
            AuditLog(
                tenant_id=tenant.id,
                action="admin_retention_purge",
                resource_type="retention",
                resource_id=str(retention_days),
                outcome="allow",
                request_id="admin-api",
            )
        )
        session.commit()
        return {
            "status": "completed",
            "retention_days": retention_days,
            "purged": {"soft_deleted_documents": purged_docs, "expired_sessions": purged_sessions},
        }


class ApiKeyCreateRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=100)
    role: str = Field(default="viewer")
    department: str | None = None
    monthly_budget_usd: float = Field(default=10.0, ge=0.0, le=100000.0)
    daily_request_limit: int = Field(default=1000, ge=1, le=1000000)


@router.post("/api-keys", summary="Issue a tenant-scoped API key with cost & request quotas")
def issue_tenant_api_key(
    payload: ApiKeyCreateRequest,
    user: AuthenticatedUser = Depends(resolve_request_user),
) -> dict[str, object]:
    from dataclasses import asdict
    from app.core.tenant_api_keys import tenant_api_key_manager

    _require_admin_if_auth_enabled(user, {"admin", "org_admin", "super_admin"})
    rec, raw_key = tenant_api_key_manager.issue_key(
        tenant_id=user.tenant_id,
        name=payload.name,
        role=payload.role,
        department=payload.department,
        monthly_budget_usd=payload.monthly_budget_usd,
        daily_request_limit=payload.daily_request_limit,
    )
    data = asdict(rec)
    data.pop("key_hash", None)
    data["api_key"] = raw_key
    return data


@router.get("/api-keys", summary="List tenant-scoped API keys (hashes redacted)")
def list_tenant_api_keys(
    user: AuthenticatedUser = Depends(resolve_request_user),
) -> dict[str, object]:
    from dataclasses import asdict
    from app.core.tenant_api_keys import tenant_api_key_manager

    _require_admin_if_auth_enabled(user, {"admin", "org_admin", "super_admin"})
    keys = []
    for rec in tenant_api_key_manager.list_keys(user.tenant_id):
        d = asdict(rec)
        d.pop("key_hash", None)
        keys.append(d)
    return {"tenant_id": user.tenant_id, "items": keys}


@router.delete("/api-keys/{key_id}", summary="Revoke a tenant-scoped API key")
def revoke_tenant_api_key(
    key_id: str,
    user: AuthenticatedUser = Depends(resolve_request_user),
) -> dict[str, object]:
    from dataclasses import asdict
    from app.core.tenant_api_keys import tenant_api_key_manager

    _require_admin_if_auth_enabled(user, {"admin", "org_admin", "super_admin"})
    try:
        rec = tenant_api_key_manager.revoke_key(tenant_id=user.tenant_id, key_id=key_id)
    except KeyError as exc:
        raise DocumentReadError(str(exc)) from exc
    d = asdict(rec)
    d.pop("key_hash", None)
    return d


@router.get("/verticals", summary="List supported industry vertical profiles (Legal, DevOps, Customer Care)")
def list_industry_verticals() -> dict[str, object]:
    from dataclasses import asdict
    from app.core.verticals import VERTICAL_PROFILES

    return {"verticals": [asdict(v) for v in VERTICAL_PROFILES.values()]}


class PlanUpdateRequest(BaseModel):
    plan_name: str = Field(..., pattern="^(starter|pro|enterprise)$")


@router.get("/billing/quota", summary="Get current tenant SaaS plan limits, monthly usage, and USD spend")
def get_tenant_billing_quota(
    user: AuthenticatedUser = Depends(resolve_request_user),
) -> dict[str, object]:
    from app.core.tenant_quota import tenant_quota_manager

    _require_admin_if_auth_enabled(user, {"admin", "org_admin", "super_admin"})
    return tenant_quota_manager.get_billing_summary(user.tenant_id)


@router.put("/billing/plan", summary="Update SaaS subscription plan for the active tenant")
def update_tenant_billing_plan(
    payload: PlanUpdateRequest,
    user: AuthenticatedUser = Depends(resolve_request_user),
) -> dict[str, object]:
    from app.core.tenant_quota import tenant_quota_manager

    _require_admin_if_auth_enabled(user, {"admin", "org_admin", "super_admin"})
    tenant_quota_manager.set_plan(user.tenant_id, payload.plan_name)
    return tenant_quota_manager.get_billing_summary(user.tenant_id)


@router.get("/scale-status", summary="Inspect distributed scale topology (Valkey/Redis, Celery, MinIO S3, PgBouncer, Read Replica)")
def get_scale_architecture_status(
    user: AuthenticatedUser = Depends(resolve_request_user),
) -> dict[str, object]:
    from app.core.distributed_store import get_distributed_store
    from app.ingestion.state_machine import IngestionJobManager
    from app.tasks.celery_app import CELERY_AVAILABLE

    _require_admin_if_auth_enabled(user, {"admin", "org_admin", "super_admin", "auditor"})
    store = get_distributed_store()
    redis_ok = store.ping() if settings.redis_url else False
    queue_depth = IngestionJobManager.distributed_queue_depth() if (not settings.redis_url or redis_ok) else 0
    return {
        "queue_backend": settings.ingestion_queue_backend,
        "celery_available": CELERY_AVAILABLE,
        "object_storage_backend": settings.object_storage_backend,
        "s3_bucket": settings.s3_bucket if settings.object_storage_backend == "s3" else None,
        "redis_configured": bool(settings.redis_url),
        "redis_reachable": redis_ok,
        "distributed_queue_depth": queue_depth,
        "pgbouncer_enabled": settings.db_use_pgbouncer,
        "read_replica_configured": bool(settings.database_read_url),
    }


@router.get("/llmops/knowledge-gaps", summary="List clustered knowledge gaps and Human Review Queue")
def list_knowledge_gaps(
    user: AuthenticatedUser = Depends(resolve_request_user),
) -> dict[str, object]:
    from app.evaluation.knowledge_gaps import knowledge_gap_queue

    _require_admin_if_auth_enabled(user, {"admin", "org_admin", "super_admin", "department_manager"})
    return knowledge_gap_queue.list_and_cluster(user.tenant_id)


class PromoteGapRequest(BaseModel):
    expected_answer: str = Field(..., min_length=1, max_length=2000)
    expected_document: str = Field(..., min_length=1, max_length=255)
    expected_role: str = Field(default="employee")


@router.post("/llmops/knowledge-gaps/{gap_id}/promote", summary="Promote reviewed knowledge gap into Golden Eval dataset format")
def promote_knowledge_gap(
    gap_id: str,
    payload: PromoteGapRequest,
    user: AuthenticatedUser = Depends(resolve_request_user),
) -> dict[str, object]:
    from dataclasses import asdict
    from app.evaluation.knowledge_gaps import knowledge_gap_queue

    _require_admin_if_auth_enabled(user, {"admin", "org_admin", "super_admin", "department_manager"})
    try:
        rec = knowledge_gap_queue.promote_to_golden_case(
            tenant_id=user.tenant_id,
            gap_id=gap_id,
            expected_answer=payload.expected_answer,
            expected_document=payload.expected_document,
            expected_role=payload.expected_role,
        )
        return asdict(rec)
    except KeyError as exc:
        raise DocumentReadError(str(exc)) from exc


class FinOpsBudgetRequest(BaseModel):
    monthly_cap_usd: float = Field(..., gt=0.0, le=1000000.0)
    department: str | None = None


@router.get("/llmops/finops/budget", summary="Evaluate Soft (80%) / Hard (100%) FinOps budget status")
def get_finops_budget_status(
    department: str | None = None,
    user: AuthenticatedUser = Depends(resolve_request_user),
) -> dict[str, object]:
    from dataclasses import asdict
    from app.ai.cost_accounting import finops_budget_guard

    _require_admin_if_auth_enabled(user, {"admin", "org_admin", "super_admin", "auditor"})
    return asdict(finops_budget_guard.evaluate(user.tenant_id, department=department))


@router.post("/llmops/finops/budget", summary="Configure monthly Soft/Hard USD budget cap for tenant/department")
def set_finops_budget_cap(
    payload: FinOpsBudgetRequest,
    user: AuthenticatedUser = Depends(resolve_request_user),
) -> dict[str, object]:
    from dataclasses import asdict
    from app.ai.cost_accounting import finops_budget_guard

    _require_admin_if_auth_enabled(user, {"admin", "org_admin", "super_admin"})
    finops_budget_guard.set_budget_cap(user.tenant_id, payload.monthly_cap_usd, department=payload.department)
    return asdict(finops_budget_guard.evaluate(user.tenant_id, department=payload.department))


class ShadowExperimentRequest(BaseModel):
    experiment_id: str = Field(..., min_length=2, max_length=64)
    candidate_name: str = Field(..., min_length=2, max_length=120)
    traffic_percent: float = Field(default=10.0, ge=0.0, le=100.0)


@router.post("/llmops/shadow-ab", summary="Configure a Shadow Deployment / A-B RAG experiment")
def configure_shadow_experiment(
    payload: ShadowExperimentRequest,
    user: AuthenticatedUser = Depends(resolve_request_user),
) -> dict[str, object]:
    from app.evaluation.shadow_ab import shadow_ab_manager

    _require_admin_if_auth_enabled(user, {"admin", "org_admin", "super_admin"})
    shadow_ab_manager.configure(
        experiment_id=payload.experiment_id,
        tenant_id=user.tenant_id,
        candidate_name=payload.candidate_name,
        traffic_percent=payload.traffic_percent,
    )
    return shadow_ab_manager.report(payload.experiment_id)


@router.get("/llmops/shadow-ab/{experiment_id}", summary="Get Shadow Deployment A/B quality comparison report")
def get_shadow_experiment_report(
    experiment_id: str,
    user: AuthenticatedUser = Depends(resolve_request_user),
) -> dict[str, object]:
    from app.evaluation.shadow_ab import shadow_ab_manager

    _require_admin_if_auth_enabled(user, {"admin", "org_admin", "super_admin", "auditor"})
    try:
        return shadow_ab_manager.report(experiment_id)
    except KeyError as exc:
        raise DocumentReadError(str(exc)) from exc


@router.post("/security/red-team", summary="Run Automated Red Teaming probes across Guardrails, RBAC, and Citations")
def run_red_team_endpoint(
    user: AuthenticatedUser = Depends(resolve_request_user),
) -> dict[str, object]:
    from app.evaluation.red_team import run_automated_red_team

    _require_admin_if_auth_enabled(user, {"admin", "org_admin", "super_admin", "auditor"})
    return run_automated_red_team()


@router.get("/security/audit-chain/verify", summary="Verify cryptographic hash-chain integrity of tenant audit logs")
def verify_audit_chain_endpoint(
    user: AuthenticatedUser = Depends(resolve_request_user),
) -> dict[str, object]:
    from app.core.audit_chain import tamper_evident_audit_chain

    _require_admin_if_auth_enabled(user, {"admin", "org_admin", "super_admin", "auditor"})
    return tamper_evident_audit_chain.verify_chain(user.tenant_id)


@router.get("/security/compliance-export", summary="Export ISO/IEC 27001 & ISO/IEC 42001 compliance evidence bundle")
def export_iso_compliance_endpoint(
    user: AuthenticatedUser = Depends(resolve_request_user),
) -> dict[str, object]:
    from app.core.audit_chain import tamper_evident_audit_chain

    _require_admin_if_auth_enabled(user, {"admin", "org_admin", "super_admin", "auditor"})
    return tamper_evident_audit_chain.export_iso_compliance_bundle(user.tenant_id)


class ByokKeyRequest(BaseModel):
    kek_secret: str = Field(..., min_length=16, max_length=256)
    key_version: int = Field(default=1, ge=1, le=1000)


@router.post("/security/byok", summary="Configure tenant-owned BYOK Key Encryption Key (KEK) for Envelope Encryption")
def configure_byok_kek_endpoint(
    payload: ByokKeyRequest,
    user: AuthenticatedUser = Depends(resolve_request_user),
) -> dict[str, object]:
    from app.core.encryption import tenant_key_manager

    _require_admin_if_auth_enabled(user, {"admin", "org_admin", "super_admin"})
    tenant_key_manager.set_tenant_kek(user.tenant_id, payload.kek_secret, key_version=payload.key_version)
    return {
        "status": "configured",
        "tenant_id": user.tenant_id,
        "key_version": payload.key_version,
    }


@router.get("/observability/traces", summary="List OpenTelemetry-compatible distributed RAG traces for current tenant")
def list_rag_traces_endpoint(
    limit: int = 20,
    user: AuthenticatedUser = Depends(resolve_request_user),
) -> dict[str, object]:
    from app.observability.tracing import rag_tracer

    _require_admin_if_auth_enabled(user, {"admin", "org_admin", "super_admin", "auditor"})
    return {
        "tenant_id": user.tenant_id,
        "traces": rag_tracer.list_traces(tenant_id=user.tenant_id, limit=max(1, min(limit, 100))),
    }
