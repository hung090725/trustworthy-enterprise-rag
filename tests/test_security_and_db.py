"""Unit tests for Lượt 2 Security (scrypt, JWT, RBAC, tenant isolation) and PostgreSQL + pgvector schema."""

from datetime import datetime, timedelta, timezone

from fastapi import Depends
from fastapi.testclient import TestClient
import jwt
from pgvector.sqlalchemy import Vector
import pytest

from app.core.config import _validate_settings, settings
from app.core.exceptions import AuthenticationError
from app.core.security import (
    AuthenticatedUser,
    can_access_document,
    create_access_token,
    decode_access_token,
    hash_password,
    require_auth,
    require_roles,
    verify_password,
)
from app.db import Base
from main import create_app

TEST_SECRET = "test-only-super-secret-key-at-least-32-chars!"


def test_password_hashing_uses_random_salt_and_verifies() -> None:
    h1 = hash_password("SecurePass#123")
    h2 = hash_password("SecurePass#123")

    assert h1 != h2
    assert h1.startswith("scrypt$")
    assert verify_password("SecurePass#123", h1) is True
    assert verify_password("WrongPass#123", h1) is False
    assert verify_password("SecurePass#123", "not-a-valid-hash") is False

    with pytest.raises(ValueError):
        hash_password("short")


def test_jwt_create_and_decode_roundtrip() -> None:
    token = create_access_token(
        user_id="user-01",
        tenant_id="tenant-abc",
        role="editor",
        department="engineering",
        email="demo@abc-corp.example.com",
        secret_key=TEST_SECRET,
    )

    user = decode_access_token(token, secret_key=TEST_SECRET)
    assert user == AuthenticatedUser(
        user_id="user-01",
        tenant_id="tenant-abc",
        role="editor",
        department="engineering",
        email="demo@abc-corp.example.com",
    )


def test_jwt_rejects_wrong_secret_and_expired_token() -> None:
    token = create_access_token(
        user_id="user-01",
        tenant_id="tenant-abc",
        role="viewer",
        secret_key=TEST_SECRET,
    )

    with pytest.raises(AuthenticationError):
        decode_access_token(token, secret_key="another-secret-key-also-at-least-32-chars!!")

    now = datetime.now(timezone.utc)
    expired_payload = {
        "sub": "user-01",
        "tenant_id": "tenant-abc",
        "role": "viewer",
        "iss": settings.jwt_issuer,
        "aud": settings.jwt_audience,
        "iat": int((now - timedelta(hours=2)).timestamp()),
        "exp": int((now - timedelta(hours=1)).timestamp()),
    }
    expired_token = jwt.encode(expired_payload, TEST_SECRET, algorithm=settings.jwt_algorithm)
    with pytest.raises(AuthenticationError):
        decode_access_token(expired_token, secret_key=TEST_SECRET)


def test_jwt_rejects_invalid_role_and_short_secret() -> None:
    with pytest.raises(ValueError):
        create_access_token(
            user_id="u1",
            tenant_id="t1",
            role="superroot",
            secret_key=TEST_SECRET,
        )
    with pytest.raises(ValueError):
        create_access_token(
            user_id="u1",
            tenant_id="t1",
            role="viewer",
            secret_key="too-short",
        )


def test_fastapi_auth_and_rbac_dependencies(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("app.core.security.settings", type(settings)(**{**settings.__dict__, "jwt_secret_key": TEST_SECRET}))
    test_app = create_app()

    @test_app.get("/_test/protected")
    def protected(user: AuthenticatedUser = Depends(require_auth)) -> dict[str, str]:
        return {"user_id": user.user_id, "tenant_id": user.tenant_id, "role": user.role}

    @test_app.get("/_test/admin-only")
    def admin_only(user: AuthenticatedUser = Depends(require_roles(["admin"]))) -> dict[str, str]:
        return {"ok": user.role}

    client = TestClient(test_app)

    assert client.get("/_test/protected").status_code == 401
    assert client.get("/_test/protected", headers={"Authorization": "Basic abc"}).status_code == 401

    viewer_token = create_access_token(
        user_id="viewer-1", tenant_id="tenant-a", role="viewer", secret_key=TEST_SECRET
    )
    ok_resp = client.get("/_test/protected", headers={"Authorization": f"Bearer {viewer_token}"})
    assert ok_resp.status_code == 200
    assert ok_resp.json()["tenant_id"] == "tenant-a"

    forbidden_resp = client.get("/_test/admin-only", headers={"Authorization": f"Bearer {viewer_token}"})
    assert forbidden_resp.status_code == 403

    admin_token = create_access_token(
        user_id="admin-1", tenant_id="tenant-a", role="admin", secret_key=TEST_SECRET
    )
    admin_resp = client.get("/_test/admin-only", headers={"Authorization": f"Bearer {admin_token}"})
    assert admin_resp.status_code == 200


def test_can_access_document_enforces_tenant_isolation_and_grants() -> None:
    admin_a = AuthenticatedUser(user_id="a1", tenant_id="tenant-a", role="admin", department="it")
    viewer_a_hr = AuthenticatedUser(user_id="v1", tenant_id="tenant-a", role="viewer", department="hr")
    editor_a_eng = AuthenticatedUser(user_id="e1", tenant_id="tenant-a", role="editor", department="eng")

    # Even admin CANNOT access another tenant's document
    assert not can_access_document(
        admin_a, document_tenant_id="tenant-b", document_classification="public"
    )
    # Same-tenant admin can read/write restricted documents
    assert can_access_document(
        admin_a,
        document_tenant_id="tenant-a",
        document_classification="restricted",
        required_permission="write",
    )
    # Internal document allows same-tenant read, denies write without grant
    assert can_access_document(
        viewer_a_hr, document_tenant_id="tenant-a", document_classification="internal"
    )
    assert not can_access_document(
        viewer_a_hr,
        document_tenant_id="tenant-a",
        document_classification="internal",
        required_permission="write",
    )
    # Confidential document denied without grant, allowed with matching department/user grant
    assert not can_access_document(
        viewer_a_hr, document_tenant_id="tenant-a", document_classification="confidential"
    )
    assert can_access_document(
        viewer_a_hr,
        document_tenant_id="tenant-a",
        document_classification="confidential",
        document_department="hr",
        grants=[("department", "hr", "read")],
    )
    assert not can_access_document(
        editor_a_eng,
        document_tenant_id="tenant-a",
        document_classification="confidential",
        document_department="hr",
        grants=[("department", "hr", "read")],
    )
    assert can_access_document(
        editor_a_eng,
        document_tenant_id="tenant-a",
        document_classification="restricted",
        grants=[("user", "e1", "write")],
        required_permission="write",
    )


def test_sqlalchemy_pgvector_schema_metadata() -> None:
    expected_tables = {
        "tenants",
        "users",
        "documents",
        "document_chunks",
        "document_access_grants",
        "audit_logs",
    }
    assert expected_tables.issubset(set(Base.metadata.tables.keys()))

    for table_name in ("users", "documents", "document_chunks", "document_access_grants", "audit_logs"):
        assert "tenant_id" in Base.metadata.tables[table_name].c

    embedding_col = Base.metadata.tables["document_chunks"].c["embedding"]
    assert isinstance(embedding_col.type, Vector)
    assert embedding_col.type.dim == settings.embedding_dimension


def test_health_ready_endpoint_reports_db_status() -> None:
    client = TestClient(create_app())
    response = client.get("/health/ready")

    assert response.status_code == 200
    body = response.json()
    assert "status" in body
    assert "database" in body
    assert set(body["database"].keys()) == {"configured", "reachable", "pgvector"}
    assert "auth_enabled" in body


def test_validate_settings_enforces_security_and_db_rules() -> None:
    with pytest.raises(ValueError):
        _validate_settings(500, 100, 1024, auth_enabled=True, jwt_secret_key="too-short")
    with pytest.raises(ValueError):
        _validate_settings(500, 100, 1024, db_pool_size=0)
    with pytest.raises(ValueError):
        _validate_settings(500, 100, 1024, embedding_dimension=0)
    with pytest.raises(ValueError):
        _validate_settings(500, 100, 1024, jwt_algorithm="none")
