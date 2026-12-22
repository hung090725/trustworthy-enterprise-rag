"""Enterprise OAuth2 / OIDC Single Sign-On (Google Workspace & Microsoft Entra ID)."""

from __future__ import annotations

from dataclasses import dataclass
import secrets
import threading
import time
from urllib.parse import urlencode

import httpx

from app.core.config import settings
from app.core.exceptions import AuthenticationError

SUPPORTED_SSO_PROVIDERS: tuple[str, ...] = ("google", "microsoft")


@dataclass(frozen=True)
class SsoUserInfo:
    provider: str
    email: str
    full_name: str
    subject_id: str


class _SsoStateStore:
    def __init__(self, ttl_seconds: int = 300) -> None:
        self._ttl = ttl_seconds
        self._lock = threading.Lock()
        self._states: dict[str, tuple[str, str, float]] = {}  # state -> (provider, tenant_slug, exp)

    def issue(self, provider: str, tenant_slug: str) -> str:
        token = secrets.token_urlsafe(24)
        with self._lock:
            self._states[token] = (provider, tenant_slug, time.monotonic() + self._ttl)
        return token

    def consume(self, state: str, expected_provider: str) -> str:
        now = time.monotonic()
        with self._lock:
            item = self._states.pop(state, None)
        if item is None:
            raise AuthenticationError("Invalid or expired SSO state.")
        provider, tenant_slug, exp = item
        if exp < now or provider != expected_provider:
            raise AuthenticationError("Expired or mismatched SSO state.")
        return tenant_slug


sso_state_store = _SsoStateStore()


def build_sso_authorize_url(
    *,
    provider: str,
    tenant_slug: str,
    redirect_uri: str,
) -> dict[str, str]:
    p = provider.strip().lower()
    if p not in SUPPORTED_SSO_PROVIDERS:
        raise AuthenticationError(f"Unsupported SSO provider '{provider}'.")

    state = sso_state_store.issue(p, tenant_slug.strip().lower())
    if p == "google":
        if not settings.google_oauth_client_id:
            raise AuthenticationError("GOOGLE_OAUTH_CLIENT_ID is not configured.")
        params = urlencode(
            {
                "client_id": settings.google_oauth_client_id,
                "redirect_uri": redirect_uri,
                "response_type": "code",
                "scope": "openid email profile",
                "state": state,
                "access_type": "offline",
            }
        )
        return {"provider": "google", "state": state, "authorization_url": f"https://accounts.google.com/o/oauth2/v2/auth?{params}"}

    if not settings.microsoft_oauth_client_id:
        raise AuthenticationError("MICROSOFT_OAUTH_CLIENT_ID is not configured.")
    ms_tenant = settings.microsoft_oauth_tenant or "common"
    params = urlencode(
        {
            "client_id": settings.microsoft_oauth_client_id,
            "redirect_uri": redirect_uri,
            "response_type": "code",
            "scope": "openid email profile User.Read",
            "state": state,
        }
    )
    return {
        "provider": "microsoft",
        "state": state,
        "authorization_url": f"https://login.microsoftonline.com/{ms_tenant}/oauth2/v2.0/authorize?{params}",
    }


def exchange_sso_code_for_userinfo(
    *,
    provider: str,
    code: str,
    redirect_uri: str,
    http_client: httpx.Client | None = None,
) -> SsoUserInfo:
    p = provider.strip().lower()
    client = http_client or httpx.Client(timeout=15.0, trust_env=False)

    if p == "google":
        if not settings.google_oauth_client_id or not settings.google_oauth_client_secret:
            raise AuthenticationError("Google OAuth client credentials are not configured.")
        tok_resp = client.post(
            "https://oauth2.googleapis.com/token",
            data={
                "code": code,
                "client_id": settings.google_oauth_client_id,
                "client_secret": settings.google_oauth_client_secret,
                "redirect_uri": redirect_uri,
                "grant_type": "authorization_code",
            },
        )
        tok_resp.raise_for_status()
        access_token = tok_resp.json()["access_token"]
        info_resp = client.get(
            "https://openidconnect.googleapis.com/v1/userinfo",
            headers={"Authorization": f"Bearer {access_token}"},
        )
        info_resp.raise_for_status()
        data = info_resp.json()
        return SsoUserInfo(
            provider="google",
            email=str(data["email"]).strip().lower(),
            full_name=str(data.get("name") or data["email"]).strip(),
            subject_id=str(data["sub"]),
        )

    if p == "microsoft":
        if not settings.microsoft_oauth_client_id or not settings.microsoft_oauth_client_secret:
            raise AuthenticationError("Microsoft Entra ID client credentials are not configured.")
        ms_tenant = settings.microsoft_oauth_tenant or "common"
        tok_resp = client.post(
            f"https://login.microsoftonline.com/{ms_tenant}/oauth2/v2.0/token",
            data={
                "code": code,
                "client_id": settings.microsoft_oauth_client_id,
                "client_secret": settings.microsoft_oauth_client_secret,
                "redirect_uri": redirect_uri,
                "grant_type": "authorization_code",
            },
        )
        tok_resp.raise_for_status()
        access_token = tok_resp.json()["access_token"]
        info_resp = client.get(
            "https://graph.microsoft.com/oidc/userinfo",
            headers={"Authorization": f"Bearer {access_token}"},
        )
        info_resp.raise_for_status()
        data = info_resp.json()
        email = str(data.get("email") or data.get("preferred_username") or "").strip().lower()
        if not email:
            raise AuthenticationError("Microsoft userinfo did not include an email claim.")
        return SsoUserInfo(
            provider="microsoft",
            email=email,
            full_name=str(data.get("name") or email).strip(),
            subject_id=str(data["sub"]),
        )

    raise AuthenticationError(f"Unsupported SSO provider '{provider}'.")


class Scim2DirectorySync:
    """SCIM 2.0 (RFC 7643/7644) directory sync for near-real-time Entra ID user/group revocation."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._deprovisioned_users: set[str] = set()
        self._user_groups: dict[str, set[str]] = {}

    def sync_user_groups(self, *, tenant_id: str, user_id: str, groups: list[str], active: bool = True) -> dict[str, object]:
        key = f"{tenant_id}:{user_id}"
        with self._lock:
            if not active:
                self._deprovisioned_users.add(key)
                self._user_groups.pop(key, None)
                return {"user_id": user_id, "active": False, "revoked": True, "groups": []}
            self._deprovisioned_users.discard(key)
            self._user_groups[key] = {g.strip() for g in groups if g.strip()}
            return {"user_id": user_id, "active": True, "revoked": False, "groups": sorted(self._user_groups[key])}

    def is_user_revoked(self, *, tenant_id: str, user_id: str) -> bool:
        with self._lock:
            return f"{tenant_id}:{user_id}" in self._deprovisioned_users


scim2_directory_sync = Scim2DirectorySync()
