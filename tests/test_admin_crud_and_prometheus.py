"""Tests for Admin User/Grant CRUD endpoints and Prometheus metrics exposition."""

from dataclasses import replace
import uuid

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import settings
from app.core.security import create_access_token
from app.db.models import Base, Document, Tenant
from main import create_app


def test_admin_user_crud_document_grants_and_prometheus_metrics(monkeypatch: pytest.MonkeyPatch) -> None:
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        future=True,
    )
    Base.metadata.create_all(engine)
    SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)

    tid = uuid.uuid4()
    did = uuid.uuid4()
    with SessionLocal() as s:
        s.add(Tenant(id=tid, slug="crud-corp", name="CRUD Corp"))
        s.add(
            Document(
                id=did,
                tenant_id=tid,
                source_file="secret_finance.txt",
                file_hash_sha256="a" * 64,
                classification="restricted",
                department="finance",
                status="indexed",
                original_char_count=20,
                cleaned_char_count=20,
                chunk_size=100,
                chunk_overlap=10,
            )
        )
        s.commit()

    from app.api import admin_routes
    from app.core import security as sec_mod
    from app.rag import service as rag_service

    secured = replace(
        settings,
        auth_enabled=True,
        jwt_secret_key="crud-test-secret-key-32-chars!!!",
        database_url="sqlite+pysqlite:///:memory:",
    )
    monkeypatch.setattr(sec_mod, "settings", secured)
    monkeypatch.setattr(rag_service, "settings", secured)
    monkeypatch.setattr(admin_routes, "settings", secured)
    monkeypatch.setattr(admin_routes, "get_session_factory", lambda: SessionLocal)

    client = TestClient(create_app())
    admin_tok = create_access_token(user_id="admin-1", tenant_id=str(tid), role="org_admin")
    viewer_tok = create_access_token(user_id="viewer-1", tenant_id=str(tid), role="viewer")

    # Viewer cannot create users or grants
    assert (
        client.post(
            "/api/v1/admin/users",
            headers={"Authorization": f"Bearer {viewer_tok}"},
            json={"email": "x@crud.com", "full_name": "X", "password": "StrongPassword1!"},
        ).status_code
        == 403
    )

    # Admin creates user, toggles is_active, and grants document access
    created = client.post(
        "/api/v1/admin/users",
        headers={"Authorization": f"Bearer {admin_tok}"},
        json={
            "email": "staff@crud.com",
            "full_name": "Staff User",
            "password": "StrongPassword1!",
            "role": "employee",
            "department": "hr",
        },
    )
    assert created.status_code == 200
    uid = created.json()["id"]

    toggled = client.patch(
        f"/api/v1/admin/users/{uid}",
        headers={"Authorization": f"Bearer {admin_tok}"},
        json={"is_active": False, "role": "viewer"},
    )
    assert toggled.status_code == 200
    assert toggled.json()["is_active"] is False
    assert toggled.json()["role"] == "viewer"

    granted = client.post(
        f"/api/v1/admin/documents/{did}/grants",
        headers={"Authorization": f"Bearer {admin_tok}"},
        json={"subject_type": "user", "subject_value": uid, "permission": "read"},
    )
    assert granted.status_code == 200
    assert granted.json()["permission"] == "read"

    # Prometheus endpoint requires auth when AUTH_ENABLED=true and returns text/plain
    assert client.get("/metrics/prometheus").status_code == 401
    prom = client.get("/metrics/prometheus", headers={"Authorization": f"Bearer {admin_tok}"})
    assert prom.status_code == 200
    assert "rag_http_requests_total" in prom.text
    engine.dispose()
