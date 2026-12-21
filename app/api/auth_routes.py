"""Authentication API routes: login (rate-limited), refresh rotation, logout revocation, and profile."""

from fastapi import APIRouter, Depends, Header, Request
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.core.config import settings
from app.core.exceptions import AuthenticationError
from app.core.security import (
    AuthenticatedUser,
    create_access_token,
    create_refresh_token,
    login_protection_guard,
    require_auth,
    revoke_token,
    rotate_refresh_token,
    verify_password,
)
from app.db.models import User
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
    """Verify scrypt password hash with brute-force lockout protection and issue JWT pair."""
    if not settings.database_url:
        raise AuthenticationError("Authentication database is not configured.")

    client_ip = request.client.host if request.client else "unknown"
    guard_key = f"{client_ip}:{payload.tenant_slug.strip().lower()}:{payload.email.strip().lower()}"
    login_protection_guard.check_allowed(guard_key)

    SessionLocal = get_session_factory()
    with SessionLocal() as session:
        user_row = session.execute(
            select(User).where(User.email == payload.email.strip().lower())
        ).scalar_one_or_none()
        if user_row is None or not user_row.is_active or not verify_password(payload.password, user_row.password_hash):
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
    """Revoke old refresh token and return a newly rotated (access, refresh) token pair."""
    access, refresh, user = rotate_refresh_token(payload.refresh_token)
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
