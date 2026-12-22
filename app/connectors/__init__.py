"""Enterprise Data Connectors & ACL Sync (Google Drive, SharePoint/OneDrive, Notion, Confluence, GitHub)."""

from __future__ import annotations

from dataclasses import dataclass, field
import hashlib
from typing import Protocol
import uuid

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.batching import embed_texts_in_batches
from app.ai.factory import create_embedding_provider
from app.core.config import settings
from app.db.models import Document, DocumentAccessGrant, User
from app.db.repository import DocumentRepository
from app.ingestion.pipeline import IngestionPipeline
from app.rag.cache import rag_answer_cache

SUPPORTED_CONNECTORS: tuple[str, ...] = (
    "google_drive",
    "sharepoint",
    "notion",
    "confluence",
    "github",
)


@dataclass(frozen=True)
class ExternalDocumentItem:
    external_id: str
    source_provider: str
    title: str
    content: str
    acl_emails: tuple[str, ...] = ()
    acl_roles: tuple[str, ...] = ()
    department: str | None = None
    classification: str = "internal"


class DataConnector(Protocol):
    provider_name: str

    def fetch_documents(self, *, access_token: str, source_config: dict[str, str]) -> list[ExternalDocumentItem]: ...


class _HttpConnectorBase:
    def __init__(self, *, http_client: httpx.Client | None = None) -> None:
        self._client = http_client or httpx.Client(timeout=20.0, trust_env=False)


class GoogleDriveConnector(_HttpConnectorBase):
    provider_name = "google_drive"

    def fetch_documents(self, *, access_token: str, source_config: dict[str, str]) -> list[ExternalDocumentItem]:
        folder_id = source_config.get("folder_id", "root")
        headers = {"Authorization": f"Bearer {access_token}"}
        resp = self._client.get(
            "https://www.googleapis.com/drive/v3/files",
            params={"q": f"'{folder_id}' in parents and trashed = false", "fields": "files(id,name,mimeType)"},
            headers=headers,
        )
        resp.raise_for_status()
        items: list[ExternalDocumentItem] = []
        for f in resp.json().get("files", []):
            fid = str(f["id"])
            perms_resp = self._client.get(
                f"https://www.googleapis.com/drive/v3/files/{fid}/permissions",
                params={"fields": "permissions(emailAddress,role)"},
                headers=headers,
            )
            emails: list[str] = []
            if perms_resp.status_code == 200:
                emails = [
                    str(p["emailAddress"]).strip().lower()
                    for p in perms_resp.json().get("permissions", [])
                    if p.get("emailAddress")
                ]
            dl = self._client.get(f"https://www.googleapis.com/drive/v3/files/{fid}?alt=media", headers=headers)
            if dl.status_code == 200 and dl.text.strip():
                items.append(
                    ExternalDocumentItem(
                        external_id=fid,
                        source_provider=self.provider_name,
                        title=str(f.get("name", fid)),
                        content=dl.text,
                        acl_emails=tuple(emails),
                        classification="restricted" if emails else "internal",
                    )
                )
        return items


class SharePointConnector(_HttpConnectorBase):
    provider_name = "sharepoint"

    def fetch_documents(self, *, access_token: str, source_config: dict[str, str]) -> list[ExternalDocumentItem]:
        drive_id = source_config.get("drive_id", "default")
        headers = {"Authorization": f"Bearer {access_token}"}
        resp = self._client.get(
            f"https://graph.microsoft.com/v1.0/drives/{drive_id}/root/children",
            headers=headers,
        )
        resp.raise_for_status()
        items: list[ExternalDocumentItem] = []
        for entry in resp.json().get("value", []):
            item_id = str(entry["id"])
            dl_url = entry.get("@microsoft.graph.downloadUrl") or f"https://graph.microsoft.com/v1.0/drives/{drive_id}/items/{item_id}/content"
            dl = self._client.get(dl_url, headers=headers)
            if dl.status_code == 200 and dl.text.strip():
                items.append(
                    ExternalDocumentItem(
                        external_id=item_id,
                        source_provider=self.provider_name,
                        title=str(entry.get("name", item_id)),
                        content=dl.text,
                    )
                )
        return items


class NotionConnector(_HttpConnectorBase):
    provider_name = "notion"

    def fetch_documents(self, *, access_token: str, source_config: dict[str, str]) -> list[ExternalDocumentItem]:
        headers = {"Authorization": f"Bearer {access_token}", "Notion-Version": "2022-06-28"}
        resp = self._client.post(
            "https://api.notion.com/v1/search",
            headers=headers,
            json={"filter": {"value": "page", "property": "object"}},
        )
        resp.raise_for_status()
        items: list[ExternalDocumentItem] = []
        for page in resp.json().get("results", []):
            pid = str(page["id"])
            blocks = self._client.get(f"https://api.notion.com/v1/blocks/{pid}/children", headers=headers)
            if blocks.status_code == 200:
                lines = [
                    "".join(rt.get("plain_text", "") for rt in b.get(b.get("type", ""), {}).get("rich_text", []))
                    for b in blocks.json().get("results", [])
                ]
                content = "\n".join(l for l in lines if l.strip())
                if content:
                    items.append(
                        ExternalDocumentItem(
                            external_id=pid,
                            source_provider=self.provider_name,
                            title=str(page.get("title") or f"notion-{pid}.md"),
                            content=content,
                        )
                    )
        return items


class ConfluenceConnector(_HttpConnectorBase):
    provider_name = "confluence"

    def fetch_documents(self, *, access_token: str, source_config: dict[str, str]) -> list[ExternalDocumentItem]:
        base_url = source_config.get("base_url", "https://example.atlassian.net/wiki").rstrip("/")
        space_key = source_config.get("space_key", "ENG")
        headers = {"Authorization": f"Bearer {access_token}", "Accept": "application/json"}
        resp = self._client.get(
            f"{base_url}/rest/api/content",
            params={"spaceKey": space_key, "expand": "body.storage"},
            headers=headers,
        )
        resp.raise_for_status()
        items: list[ExternalDocumentItem] = []
        for page in resp.json().get("results", []):
            body = page.get("body", {}).get("storage", {}).get("value", "")
            if body.strip():
                items.append(
                    ExternalDocumentItem(
                        external_id=str(page["id"]),
                        source_provider=self.provider_name,
                        title=str(page.get("title", page["id"])),
                        content=body,
                    )
                )
        return items


class GitHubConnector(_HttpConnectorBase):
    provider_name = "github"

    def fetch_documents(self, *, access_token: str, source_config: dict[str, str]) -> list[ExternalDocumentItem]:
        repo = source_config.get("repo", "")
        path = source_config.get("path", "docs")
        headers = {"Authorization": f"Bearer {access_token}", "Accept": "application/vnd.github+json"}
        resp = self._client.get(f"https://api.github.com/repos/{repo}/contents/{path}", headers=headers)
        resp.raise_for_status()
        items: list[ExternalDocumentItem] = []
        for entry in resp.json():
            if entry.get("type") == "file" and entry.get("download_url"):
                dl = self._client.get(entry["download_url"], headers=headers)
                if dl.status_code == 200 and dl.text.strip():
                    items.append(
                        ExternalDocumentItem(
                            external_id=str(entry["sha"]),
                            source_provider=self.provider_name,
                            title=str(entry["name"]),
                            content=dl.text,
                        )
                    )
        return items


def get_connector(provider: str, *, http_client: httpx.Client | None = None) -> DataConnector:
    mapping = {
        "google_drive": GoogleDriveConnector,
        "sharepoint": SharePointConnector,
        "notion": NotionConnector,
        "confluence": ConfluenceConnector,
        "github": GitHubConnector,
    }
    cls = mapping.get(provider.strip().lower())
    if cls is None:
        raise ValueError(f"Unsupported connector '{provider}'. Supported: {', '.join(SUPPORTED_CONNECTORS)}")
    return cls(http_client=http_client)


@dataclass
class ConnectorSyncReport:
    provider: str
    tenant_id: str
    synced_documents: int = 0
    synced_acl_grants: int = 0
    skipped_empty: int = 0
    document_ids: list[str] = field(default_factory=list)


def sync_external_documents(
    *,
    provider: str,
    tenant_id: str,
    items: list[ExternalDocumentItem],
    session: Session | None = None,
    embedder=None,
) -> ConnectorSyncReport:
    """Ingest external documents and synchronize source ACLs into document_access_grants."""
    report = ConnectorSyncReport(provider=provider, tenant_id=tenant_id)
    pipeline = IngestionPipeline()

    for item in items:
        if not item.content.strip():
            report.skipped_empty += 1
            continue
        source_name = f"{provider}:{item.title}"
        res = pipeline.process_raw_text(raw_text=item.content, source_file=source_name)

        if session is not None and settings.database_url:
            tid = uuid.UUID(tenant_id)
            active_embedder = embedder or create_embedding_provider()
            vecs = embed_texts_in_batches(active_embedder, [c.content for c in res.chunks])
            doc_obj, _ = DocumentRepository(session).save_ingested_document(
                tenant_id=tid,
                result=res,
                raw_content_for_hash=item.content,
                classification=item.classification,
                department=item.department,
                embeddings=vecs,
                request_id=f"sync-{provider}",
            )
            # Sync ACL emails -> DocumentAccessGrant
            for email in item.acl_emails:
                u = session.execute(
                    select(User).where(User.tenant_id == tid, User.email == email.strip().lower())
                ).scalar_one_or_none()
                if u is not None:
                    session.add(
                        DocumentAccessGrant(
                            tenant_id=tid,
                            document_id=doc_obj.id,
                            subject_type="user",
                            subject_value=str(u.id),
                            permission="read",
                        )
                    )
                    report.synced_acl_grants += 1
            for role_name in item.acl_roles:
                session.add(
                    DocumentAccessGrant(
                        tenant_id=tid,
                        document_id=doc_obj.id,
                        subject_type="role",
                        subject_value=role_name.strip().lower(),
                        permission="read",
                    )
                )
                report.synced_acl_grants += 1
            report.document_ids.append(str(doc_obj.id))
        else:
            doc_hash = hashlib.sha256(f"{tenant_id}:{provider}:{item.external_id}".encode()).hexdigest()[:16]
            report.document_ids.append(doc_hash)
            report.synced_acl_grants += len(item.acl_emails) + len(item.acl_roles)

        report.synced_documents += 1

    if session is not None:
        session.commit()
    rag_answer_cache.bump_tenant_version(tenant_id)
    return report


CRAWL_PLANES: tuple[str, ...] = ("content_crawl", "identity_crawl", "activity_crawl")
SYNC_MODES: tuple[str, ...] = ("full", "incremental", "deletion", "permission_sync")
DEFAULT_MAX_ACL_ENTRIES_PER_DOC = 500


@dataclass(frozen=True)
class CanonicalIdentityPrincipal:
    principal_id: str
    source_provider: str
    email: str
    groups: tuple[str, ...]
    active: bool = True


def evaluate_default_closed_acl_quarantine(
    item: ExternalDocumentItem,
    *,
    max_acl_entries: int = DEFAULT_MAX_ACL_ENTRIES_PER_DOC,
) -> dict[str, object]:
    """Default-Closed Connector Guard: quarantine any confidential/restricted doc missing ACLs or exceeding ACL limit."""
    total_acl = len(item.acl_emails) + len(item.acl_roles)
    if total_acl > max_acl_entries:
        return {
            "external_id": item.external_id,
            "quarantined": True,
            "reason": f"acl_entry_limit_exceeded:{total_acl}>{max_acl_entries}",
        }
    if item.classification in {"confidential", "restricted"} and total_acl == 0:
        return {
            "external_id": item.external_id,
            "quarantined": True,
            "reason": "missing_acl_on_protected_document_default_closed",
        }
    return {"external_id": item.external_id, "quarantined": False, "reason": "acl_verified"}


def plan_connector_sync_cycle(
    *,
    provider: str,
    mode: str,
    items: list[ExternalDocumentItem],
    identities: list[CanonicalIdentityPrincipal] | None = None,
    deleted_external_ids: list[str] | None = None,
) -> dict[str, object]:
    """Plan a 3-Plane (Content/Identity/Activity) sync cycle with Default-Closed ACL Quarantine."""
    if mode not in SYNC_MODES:
        raise ValueError(f"Unsupported sync mode '{mode}'. Allowed: {SYNC_MODES}")
    quarantined = []
    admitted = []
    for it in items:
        verdict = evaluate_default_closed_acl_quarantine(it)
        if verdict["quarantined"]:
            quarantined.append(verdict)
        else:
            admitted.append(it.external_id)
    return {
        "provider": provider,
        "sync_mode": mode,
        "crawl_planes": list(CRAWL_PLANES),
        "admitted_count": len(admitted),
        "quarantined_count": len(quarantined),
        "quarantined": quarantined,
        "identities_synced": len(identities or []),
        "deletions_queued": len(deleted_external_ids or []),
    }
