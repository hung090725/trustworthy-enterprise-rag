"""Tests for SaaS Readiness: Industry Verticals, Tenant Quota/Billing, Google/Microsoft SSO, and DB RBAC."""

from dataclasses import replace
import uuid

from fastapi.testclient import TestClient
import httpx
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core import security as sec_mod
from app.core import sso as sso_mod
from app.core.config import settings
from app.core.exceptions import AuthorizationError
from app.core.security import AuthenticatedUser, resolve_user_permissions
from app.core.tenant_quota import TenantQuotaManager
from app.db.models import Base, Permission, Role, RolePermission, Tenant, User, UserRole
from main import app


def test_industry_verticals_and_billing_quota_endpoints():
    client = TestClient(app)

    v_res = client.get("/api/v1/admin/verticals")
    assert v_res.status_code == 200
    ids = {v["vertical_id"] for v in v_res.json()["verticals"]}
    assert {"general_enterprise", "legal_compliance", "devops_copilot", "customer_care"}.issubset(ids)

    q_res = client.get("/api/v1/admin/billing/quota", headers={"X-Demo-Role": "admin"})
    assert q_res.status_code == 200
    assert q_res.json()["usage"]["plan_name"] == "enterprise"

    p_res = client.put(
        "/api/v1/admin/billing/plan",
        headers={"X-Demo-Role": "admin"},
        json={"plan_name": "pro"},
    )
    assert p_res.status_code == 200
    assert p_res.json()["usage"]["plan_name"] == "pro"
    assert p_res.json()["limits"]["max_documents"] == 10000


def test_tenant_quota_manager_enforces_budget_and_ocr_limits():
    qm = TenantQuotaManager()
    qm.set_plan("t-saas", "starter")
    qm.check_and_consume_document("t-saas", ocr_pages=500)
    with pytest.raises(AuthorizationError):
        qm.check_and_consume_document("t-saas", ocr_pages=1)

    qm.record_spend("t-saas", 25.0)
    with pytest.raises(AuthorizationError):
        qm.check_and_consume_query("t-saas")


def test_google_and_microsoft_sso_authorize_and_callback(monkeypatch):
    monkeypatch.setattr(
        sec_mod,
        "settings",
        replace(settings, jwt_secret_key="test-jwt-secret-key-at-least-32-chars-long"),
    )
    monkeypatch.setattr(
        sso_mod,
        "settings",
        replace(
            settings,
            google_oauth_client_id="g-client-id",
            google_oauth_client_secret="g-secret",
            microsoft_oauth_client_id="ms-client-id",
            microsoft_oauth_client_secret="ms-secret",
            microsoft_oauth_tenant="common",
        ),
    )

    def mock_handler(req: httpx.Request) -> httpx.Response:
        url = str(req.url)
        if "oauth2.googleapis.com/token" in url:
            return httpx.Response(200, json={"access_token": "g-access"})
        if "openidconnect.googleapis.com/v1/userinfo" in url:
            return httpx.Response(200, json={"sub": "g-123", "email": "sso.user@abc.com", "name": "SSO User"})
        return httpx.Response(404)

    monkeypatch.setattr(
        "app.api.auth_routes.exchange_sso_code_for_userinfo",
        lambda **kw: sso_mod.exchange_sso_code_for_userinfo(
            **kw,
            http_client=httpx.Client(transport=httpx.MockTransport(mock_handler)),
        ),
    )

    client = TestClient(app)
    auth_res = client.get("/api/v1/auth/sso/google/authorize?tenant_slug=abc-corp")
    assert auth_res.status_code == 200
    assert "accounts.google.com" in auth_res.json()["authorization_url"]
    state = auth_res.json()["state"]

    cb_res = client.post(
        "/api/v1/auth/sso/google/callback",
        json={
            "code": "auth-code-xyz",
            "state": state,
            "redirect_uri": "http://127.0.0.1:8000/api/v1/auth/sso/callback",
        },
    )
    assert cb_res.status_code == 200
    body = cb_res.json()
    assert body["access_token"]
    assert body["refresh_token"]
    assert body["email"] == "sso.user@abc.com"


def test_dynamic_db_user_roles_and_role_permissions_resolution():
    engine = create_engine("sqlite+pysqlite:///:memory:", future=True)
    Base.metadata.create_all(engine)
    SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)

    tid = uuid.uuid4()
    uid = uuid.uuid4()
    rid = uuid.uuid4()
    pid = uuid.uuid4()
    with SessionLocal() as session:
        session.add(Tenant(id=tid, slug="rbac-corp", name="RBAC Corp"))
        session.add(
            User(
                id=uid,
                tenant_id=tid,
                email="legal@rbac.com",
                full_name="Legal Reviewer",
                hashed_password="hash",
                role="employee",
                is_active=True,
            )
        )
        session.add(Role(id=rid, tenant_id=tid, name="legal_reviewer", description="Legal"))
        session.add(Permission(id=pid, code="legal:contract_audit", description="Audit contracts"))
        session.flush()
        session.add(UserRole(tenant_id=tid, user_id=uid, role_id=rid))
        session.add(RolePermission(tenant_id=tid, role_id=rid, permission_id=pid))
        session.commit()

        user = AuthenticatedUser(user_id=str(uid), tenant_id=str(tid), role="employee")
        perms = resolve_user_permissions(session, user)
        assert "legal:contract_audit" in perms
