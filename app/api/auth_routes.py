"""Authentication API routes: login, refresh rotation, logout, session management, and password reset."""

from fastapi import APIRouter, Depends, Header, Request
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.core.config import settings
from app.core.exceptions import AuthenticationError
from app.core.mailer import send_password_reset_email
from app.core.security import (
    AuthenticatedUser,
    create_access_token,
    create_refresh_token,
    decode_access_token,
    hash_password,
    login_protection_guard,
    password_reset_store,
    require_auth,
    revoke_token,
    rotate_refresh_token,
    session_registry,
    verify_password,
)
from app.db.models import Tenant, User
from app.db.session import get_session_factory

router = APIRouter(prefix="/api/v1/auth", tags=["Authentication"])


class LoginRequest(BaseModel):
    tenant_slug: str = Field(..., min_length=1, max_length=64)
    email: str = Field(..., min_length=3, max_length=255)
    password: str = Field(..., min_length=8, max_length=256)


class RefreshRequest(BaseModel):
    refresh_token: str = Field(..., min_length=10)


class LogoutRequest(BaseModel):
    refresh_token: str | None = Field(default=None)


class PasswordResetRequest(BaseModel):
    tenant_slug: str = Field(..., min_length=1, max_length=64)
    email: str = Field(..., min_length=3, max_length=255)


class PasswordResetConfirmRequest(BaseModel):
    reset_token: str = Field(..., min_length=16)
    new_password: str = Field(..., min_length=8, max_length=256)


class TokenPairResponse(BaseModel):
    token_type: str = "bearer"
    access_token: str
    refresh_token: str
    user_id: str
    tenant_id: str
    role: str
    department: str | None = None


@router.post("/login", response_model=TokenPairResponse, summary="Authenticate and issue access + refresh tokens")
def login_endpoint(payload: LoginRequest, request: Request) -> TokenPairResponse:
    """Verify scrypt password hash with tenant binding + brute-force lockout protection."""
    if not settings.database_url:
        raise AuthenticationError("Authentication database is not configured.")

    client_ip = request.client.host if request.client else "unknown"
    slug = payload.tenant_slug.strip().lower()
    email = payload.email.strip().lower()
    guard_key = f"{client_ip}:{slug}:{email}"
    login_protection_guard.check_allowed(guard_key)

    SessionLocal = get_session_factory()
    with SessionLocal() as session:
        user_row = session.execute(
            select(User)
            .join(Tenant, Tenant.id == User.tenant_id)
            .where(Tenant.slug == slug, User.email == email)
        ).scalar_one_or_none()
        if user_row is None or not user_row.is_active or not verify_password(payload.password, user_row.hashed_password):
            login_protection_guard.record_failure(guard_key)
            raise AuthenticationError("Invalid email or password.")

        login_protection_guard.record_success(guard_key)
        access = create_access_token(
            user_id=str(user_row.id),
            tenant_id=str(user_row.tenant_id),
            role=user_row.role,
            department=user_row.department,
            email=user_row.email,
        )
        refresh = create_refresh_token(
            user_id=str(user_row.id),
            tenant_id=str(user_row.tenant_id),
            role=user_row.role,
            department=user_row.department,
            email=user_row.email,
        )
        session_registry.register(decode_access_token(access))
        return TokenPairResponse(
            access_token=access,
            refresh_token=refresh,
            user_id=str(user_row.id),
            tenant_id=str(user_row.tenant_id),
            role=user_row.role,
            department=user_row.department,
        )


@router.post("/refresh", response_model=TokenPairResponse, summary="Rotate refresh token and issue new JWT pair")
def refresh_endpoint(payload: RefreshRequest) -> TokenPairResponse:
    """Revoke old refresh token, verify user is still active in DB, and return rotated JWT pair."""
    import uuid as _uuid

    access, refresh, user = rotate_refresh_token(payload.refresh_token)
    if settings.database_url:
        try:
            uid = _uuid.UUID(user.user_id)
        except ValueError:
            uid = None
        if uid is not None:
            SessionLocal = get_session_factory()
            with SessionLocal() as session:
                user_row = session.execute(
                    select(User).where(User.id == uid, User.deleted_at.is_(None))
                ).scalar_one_or_none()
                if user_row is None or not user_row.is_active:
                    revoke_token(access, expected_type="access")
                    revoke_token(refresh, expected_type="refresh")
                    raise AuthenticationError("User account is inactive or no longer exists.")
                if user_row.role != user.role or user_row.department != user.department:
                    revoke_token(access, expected_type="access")
                    revoke_token(refresh, expected_type="refresh")
                    access = create_access_token(
                        user_id=str(user_row.id),
                        tenant_id=str(user_row.tenant_id),
                        role=user_row.role,
                        department=user_row.department,
                        email=user_row.email,
                    )
                    refresh = create_refresh_token(
                        user_id=str(user_row.id),
                        tenant_id=str(user_row.tenant_id),
                        role=user_row.role,
                        department=user_row.department,
                        email=user_row.email,
                    )
                    user = decode_access_token(access)
    session_registry.register(decode_access_token(access))
    return TokenPairResponse(
        access_token=access,
        refresh_token=refresh,
        user_id=user.user_id,
        tenant_id=user.tenant_id,
        role=user.role,
        department=user.department,
    )


@router.post("/logout", summary="Revoke active access and/or refresh tokens")
def logout_endpoint(
    payload: LogoutRequest | None = None,
    authorization: str | None = Header(default=None, alias="Authorization"),
) -> dict[str, str]:
    """Revoke caller tokens immediately so subsequent requests with them fail."""
    if authorization and authorization.lower().startswith("bearer "):
        revoke_token(authorization.split(" ", 1)[1].strip(), expected_type="access")
    if payload and payload.refresh_token:
        revoke_token(payload.refresh_token, expected_type="refresh")
    return {"status": "revoked"}


@router.get("/sessions", summary="List active sessions for the authenticated user")
def list_sessions_endpoint(user: AuthenticatedUser = Depends(require_auth)) -> dict[str, object]:
    """Return active non-revoked sessions scoped to caller user_id and tenant_id."""
    sessions = session_registry.list_for_user(user.user_id, user.tenant_id)
    return {
        "user_id": user.user_id,
        "active_sessions": [
            {
                "session_id": s.session_id,
                "role": s.role,
                "issued_at": s.issued_at,
                "expires_at": s.expires_at,
            }
            for s in sessions
        ],
    }


@router.post("/sessions/revoke-all", summary="Revoke all active sessions of the authenticated user")
def revoke_all_sessions_endpoint(user: AuthenticatedUser = Depends(require_auth)) -> dict[str, object]:
    """Terminate all active sessions for the authenticated caller."""
    count = session_registry.revoke_all_for_user(user.user_id, user.tenant_id)
    if user.jti:
        revoke_token_id = user.jti
        from app.core.security import token_revocation_store

        token_revocation_store.revoke(revoke_token_id, user.exp)
    return {"status": "all_sessions_revoked", "revoked_count": count}


@router.post("/password-reset/request", summary="Request a time-limited password reset (never leaks user existence)")
def request_password_reset(payload: PasswordResetRequest) -> dict[str, str]:
    """Generate a hashed single-use reset token internally if user exists; always return neutral message."""
    if settings.database_url:
        slug = payload.tenant_slug.strip().lower()
        email = payload.email.strip().lower()
        SessionLocal = get_session_factory()
        with SessionLocal() as session:
            user_row = session.execute(
                select(User)
                .join(Tenant, Tenant.id == User.tenant_id)
                .where(Tenant.slug == slug, User.email == email, User.is_active.is_(True))
            ).scalar_one_or_none()
            if user_row is not None:
                raw_reset = password_reset_store.create_token(str(user_row.id), str(user_row.tenant_id))
                send_password_reset_email(to_email=user_row.email, reset_token=raw_reset, tenant_slug=slug)
    return {"status": "If the account exists, a password reset instruction has been issued."}


@router.post("/password-reset/confirm", summary="Confirm password reset using single-use token and revoke sessions")
def confirm_password_reset(payload: PasswordResetConfirmRequest) -> dict[str, str]:
    """Consume single-use reset token, update scrypt hash, and revoke all existing sessions."""
    user_id, tenant_id = password_reset_store.consume_token(payload.reset_token)
    new_hash = hash_password(payload.new_password)
    if settings.database_url:
        import uuid as _uuid

        SessionLocal = get_session_factory()
        with SessionLocal() as session:
            user_row = session.execute(
                select(User).where(User.id == _uuid.UUID(user_id), User.tenant_id == _uuid.UUID(tenant_id))
            ).scalar_one_or_none()
            if user_row is not None:
                user_row.hashed_password = new_hash
                session.commit()
    session_registry.revoke_all_for_user(user_id, tenant_id)
    return {"status": "password_updated"}


@router.get("/me", summary="Return verified identity of current JWT caller")
def me_endpoint(user: AuthenticatedUser = Depends(require_auth)) -> dict[str, object]:
    """Return non-sensitive claims of the authenticated user."""
    return {
        "user_id": user.user_id,
        "tenant_id": user.tenant_id,
        "role": user.role,
        "department": user.department,
        "email": user.email,
    }
