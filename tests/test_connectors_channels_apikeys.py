"""Tests for Data Connectors + ACL Sync, Multi-Channel Bot Webhooks, Embeddable Widget, and Tenant API Keys."""

import hashlib
import hmac
import json
import uuid

from fastapi.testclient import TestClient
import httpx
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from app.channels import format_channel_reply, parse_channel_message, verify_hmac_sha256
from app.connectors import ExternalDocumentItem, GoogleDriveConnector, sync_external_documents
from app.core.tenant_api_keys import TenantApiKeyManager
from app.db.models import Base, DocumentAccessGrant, Tenant, User
from app.rag.routes import get_llm
from main import app


class _ChannelStubLLM:
    llm_model = "channel-stub"

    def generate(self, prompt: str, *, system: str = "", temperature: float = 0.1, json_mode: bool = False) -> str:
        ev_id = "02_chinh_sach_nghi_phep.txt#chunk-0"
        quote = "12 ngày"
        if "[EVIDENCE_ID=" in prompt:
            block = prompt.split("[EVIDENCE_ID=", 1)[1]
            ev_id = block.split(" ", 1)[0].strip()
            lines = [ln.strip() for ln in block.splitlines()[1:] if ln.strip() and not ln.strip().startswith("<")]
            for ln in lines:
                if "12" in ln:
                    quote = ln[:120]
                    break
            else:
                if lines:
                    quote = lines[0][:120]
        return json.dumps(
            {
                "claims": [
                    {
                        "statement": "Nhân viên chính thức được hưởng 12 ngày nghỉ phép năm.",
                        "evidence_id": ev_id,
                        "quote": quote,
                    }
                ]
            },
            ensure_ascii=False,
        )


def test_tenant_api_key_quota_spend_and_revocation():
    mgr = TenantApiKeyManager()
    rec, raw_key = mgr.issue_key(
        tenant_id="tenant-crm",
        name="CRM Integration",
        role="employee",
        department="sales",
        monthly_budget_usd=0.05,
        daily_request_limit=2,
    )
    assert raw_key.startswith("rag_live_")
    assert rec.key_hash != raw_key

    u1, _ = mgr.authenticate_and_consume(raw_key)
    assert u1.tenant_id == "tenant-crm"
    assert u1.role == "employee"

    mgr.record_spend(rec.key_id, 0.05)
    try:
        mgr.authenticate_and_consume(raw_key)
        assert False, "Expected budget exceeded error"
    except Exception as exc:
        assert "budget" in str(exc).lower()

    revoked = mgr.revoke_key(tenant_id="tenant-crm", key_id=rec.key_id)
    assert revoked.revoked is True


def test_rag_as_a_service_via_x_api_key_and_admin_crud():
    client = TestClient(app)
    app.dependency_overrides[get_llm] = lambda: _ChannelStubLLM()
    try:
        create_res = client.post(
            "/api/v1/admin/api-keys",
            headers={"X-Demo-Role": "admin", "X-Demo-Tenant": "tenant-abc-demo"},
            json={"name": "ERP Bot", "role": "employee", "daily_request_limit": 5, "monthly_budget_usd": 5.0},
        )
        assert create_res.status_code == 200
        created = create_res.json()
        raw_key = created["api_key"]

        ask_res = client.post(
            "/api/v1/rag/ask",
            headers={"X-API-Key": raw_key},
            json={"question": "Nhân viên chính thức được nghỉ phép mấy ngày?", "top_k": 3, "use_db": False},
        )
        assert ask_res.status_code == 200
        assert ask_res.json()["status"] == "verified"

        list_res = client.get("/api/v1/admin/api-keys", headers={"X-Demo-Role": "admin"})
        assert list_res.status_code == 200
        assert any(k["key_id"] == created["key_id"] for k in list_res.json()["items"])

        del_res = client.delete(f"/api/v1/admin/api-keys/{created['key_id']}", headers={"X-Demo-Role": "admin"})
        assert del_res.status_code == 200
        assert del_res.json()["revoked"] is True
    finally:
        app.dependency_overrides.clear()


def test_google_drive_connector_and_acl_sync_to_db(monkeypatch):
    def handler(req: httpx.Request) -> httpx.Response:
        url = str(req.url)
        if "/drive/v3/files?" in url:
            return httpx.Response(200, json={"files": [{"id": "file-1", "name": "hr_secret.txt"}]})
        if "/permissions" in url:
            return httpx.Response(200, json={"permissions": [{"emailAddress": "alice@abc.com", "role": "reader"}]})
        if "alt=media" in url:
            return httpx.Response(200, text="Chính sách thưởng cuối năm dành riêng cho nhân sự được cấp quyền.")
        return httpx.Response(404)

    conn = GoogleDriveConnector(http_client=httpx.Client(transport=httpx.MockTransport(handler)))
    fetched = conn.fetch_documents(access_token="tok", source_config={"folder_id": "root"})
    assert len(fetched) == 1
    assert fetched[0].acl_emails == ("alice@abc.com",)

    engine = create_engine("sqlite+pysqlite:///:memory:", future=True)
    Base.metadata.create_all(engine)
    SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)

    tid = uuid.uuid4()
    with SessionLocal() as session:
        session.add(Tenant(id=tid, slug="abc-corp", name="ABC Corp"))
        session.add(
            User(
                id=uuid.uuid4(),
                tenant_id=tid,
                email="alice@abc.com",
                full_name="Alice Nguyen",
                hashed_password="hashed",
                role="employee",
                is_active=True,
            )
        )
        session.commit()

    import app.connectors as conn_mod
    from app.core.config import settings
    from dataclasses import replace

    monkeypatch.setattr(conn_mod, "settings", replace(settings, database_url="sqlite+pysqlite:///:memory:"))

    class _StubEmbedder:
        def embed(self, texts):
            return [[0.1] * 768 for _ in texts]

    with SessionLocal() as session:
        report = sync_external_documents(
            provider="google_drive",
            tenant_id=str(tid),
            items=fetched,
            session=session,
            embedder=_StubEmbedder(),
        )
        assert report.synced_documents == 1
        assert report.synced_acl_grants == 1
        grants = session.execute(select(DocumentAccessGrant)).scalars().all()
        assert len(grants) == 1


def test_connector_sync_endpoint_and_multi_channel_webhooks_and_widget():
    client = TestClient(app)

    sync_res = client.post(
        "/api/v1/connectors/sync",
        headers={"X-Demo-Role": "admin", "X-Demo-Tenant": "tenant-abc-demo"},
        json={
            "provider": "notion",
            "inline_items": [
                {
                    "external_id": "page-1",
                    "title": "Onboarding",
                    "content": "Hướng dẫn hội nhập nhân viên mới tại công ty.",
                    "acl_roles": ["employee"],
                }
            ],
            "persist_to_db": False,
        },
    )
    assert sync_res.status_code == 200
    assert sync_res.json()["synced_documents"] == 1
    assert sync_res.json()["synced_acl_grants"] == 1

    app.dependency_overrides[get_llm] = lambda: _ChannelStubLLM()
    try:
        # Slack challenge & HMAC verification
        secret = "slack-signing-secret"
        slack_body = json.dumps({"event": {"user": "U123", "text": "Nhân viên chính thức được nghỉ phép mấy ngày?"}}).encode()
        sig = "v0=" + hmac.new(secret.encode(), slack_body, hashlib.sha256).hexdigest()
        assert verify_hmac_sha256(secret, slack_body, sig, prefix="v0=") is True

        slack_res = client.post(
            "/api/v1/channels/slack/webhook",
            content=slack_body,
            headers={
                "Content-Type": "application/json",
                "X-Webhook-Secret": secret,
                "X-Slack-Signature": sig,
                "X-Demo-Role": "employee",
            },
        )
        assert slack_res.status_code == 200
        assert "12 ngày" in slack_res.json()["text"]

        zalo_res = client.post(
            "/api/v1/channels/zalo/webhook",
            headers={"X-Demo-Role": "employee"},
            json={"sender": {"id": "z1"}, "message": {"text": "Nhân viên chính thức được nghỉ phép mấy ngày?"}},
        )
        assert zalo_res.status_code == 200
        assert "12 ngày" in zalo_res.json()["message"]["text"]

        widget_res = client.get("/static/widget.js")
        assert widget_res.status_code == 200
        assert "X-API-Key" in widget_res.text
    finally:
        app.dependency_overrides.clear()
