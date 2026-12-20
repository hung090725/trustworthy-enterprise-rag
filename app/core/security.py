"""Authentication (JWT + scrypt), tenant isolation, and RBAC helpers."""

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import base64
import hashlib
import hmac
import secrets

from fastapi import Depends, Header
import jwt
from jwt import InvalidTokenError

from app.core.config import settings
from app.core.exceptions import AuthenticationError, AuthorizationError

VALID_ROLES: frozenset[str] = frozenset({"admin", "editor", "viewer", "auditor"})
_SCRYPT_N = 16384
_SCRYPT_R = 8
_SCRYPT_P = 1
_SCRYPT_DKLEN = 32


@dataclass(frozen=True)
class AuthenticatedUser:
    """Verified identity extracted from a signed JWT access token."""

    user_id: str
    tenant_id: str
    role: str
    department: str | None = None
    email: str | None = None


def hash_password(password: str) -> str:
    """Hash a plaintext password using scrypt with a unique random 16-byte salt."""
    if not password or len(password) < 8:
        raise ValueError("Password must be at least 8 characters long.")
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt,
        n=_SCRYPT_N,
        r=_SCRYPT_R,
        p=_SCRYPT_P,
        dklen=_SCRYPT_DKLEN,
    )
    salt_b64 = base64.urlsafe_b64encode(salt).decode("ascii")
    digest_b64 = base64.urlsafe_b64encode(digest).decode("ascii")
    return f"scrypt${_SCRYPT_N}${_SCRYPT_R}${_SCRYPT_P}${salt_b64}${digest_b64}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Verify a plaintext password against a stored scrypt hash in constant time."""
    if not password or not stored_hash:
        return False
    parts = stored_hash.split("$")
    if len(parts) != 6 or parts[0] != "scrypt":
        return False
    try:
        n_param, r_param, p_param = int(parts[1]), int(parts[2]), int(parts[3])
        salt = base64.urlsafe_b64decode(parts[4].encode("ascii"))
        expected_digest = base64.urlsafe_b64decode(parts[5].encode("ascii"))
        actual_digest = hashlib.scrypt(
            password.encode("utf-8"),
            salt=salt,
            n=n_param,
            r=r_param,
            p=p_param,
            dklen=len(expected_digest),
        )
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(actual_digest, expected_digest)


def _require_jwt_secret(secret_key: str | None = None) -> str:
    key = (secret_key if secret_key is not None else settings.jwt_secret_key).strip()
    if len(key) < 32:
        raise ValueError("JWT secret key must be configured with at least 32 characters.")
    return key


def create_access_token(
    *,
    user_id: str,
    tenant_id: str,
    role: str,
    department: str | None = None,
    email: str | None = None,
    expires_minutes: int | None = None,
    secret_key: str | None = None,
) -> str:
    """Create a signed JWT access token bound to a single tenant and role."""
    if not user_id.strip():
        raise ValueError("user_id must not be empty.")
    if not tenant_id.strip():
        raise ValueError("tenant_id must not be empty.")
    if role not in VALID_ROLES:
        raise ValueError(f"Invalid role '{role}'. Must be one of: {sorted(VALID_ROLES)}")

    key = _require_jwt_secret(secret_key)
    now = datetime.now(timezone.utc)
    ttl = expires_minutes if expires_minutes is not None else settings.jwt_access_token_expire_minutes
    payload = {
        "sub": user_id,
        "tenant_id": tenant_id,
        "role": role,
        "department": department,
        "email": email,
        "iss": settings.jwt_issuer,
        "aud": settings.jwt_audience,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=ttl)).timestamp()),
    }
    return jwt.encode(payload, key, algorithm=settings.jwt_algorithm)


def decode_access_token(token: str, *, secret_key: str | None = None) -> AuthenticatedUser:
    """Decode and strictly verify a JWT access token."""
    if not token or not token.strip():
        raise AuthenticationError("Missing authentication token.")
    try:
        key = _require_jwt_secret(secret_key)
    except ValueError as exc:
        raise AuthenticationError("Authentication service is not properly configured.") from exc

    try:
        payload = jwt.decode(
            token,
            key,
            algorithms=[settings.jwt_algorithm],
            issuer=settings.jwt_issuer,
            audience=settings.jwt_audience,
            options={"require": ["sub", "tenant_id", "role", "exp", "iat", "iss", "aud"]},
        )
    except InvalidTokenError as exc:
        raise AuthenticationError("Invalid or expired authentication token.") from exc

    user_id = str(payload.get("sub", "")).strip()
    tenant_id = str(payload.get("tenant_id", "")).strip()
    role = str(payload.get("role", "")).strip()

    if not user_id or not tenant_id or role not in VALID_ROLES:
        raise AuthenticationError("Authentication token claims are invalid.")

    department = payload.get("department")
    email = payload.get("email")
    return AuthenticatedUser(
        user_id=user_id,
        tenant_id=tenant_id,
        role=role,
        department=str(department) if department is not None else None,
        email=str(email) if email is not None else None,
    )


def _extract_bearer_token(authorization: str | None) -> str | None:
    if not authorization:
        return None
    parts = authorization.strip().split(" ", 1)
    if len(parts) != 2 or parts[0].lower() != "bearer":
        raise AuthenticationError("Authorization header must use Bearer scheme.")
    token = parts[1].strip()
    if not token:
        raise AuthenticationError("Bearer token must not be empty.")
    return token


def get_optional_user(
    authorization: str | None = Header(default=None, alias="Authorization"),
) -> AuthenticatedUser | None:
    """Return the authenticated user if a valid Bearer token is provided, else None."""
    token = _extract_bearer_token(authorization)
    if token is None:
        return None
    return decode_access_token(token)


def require_auth(
    authorization: str | None = Header(default=None, alias="Authorization"),
) -> AuthenticatedUser:
    """FastAPI dependency requiring a valid Bearer JWT token."""
    token = _extract_bearer_token(authorization)
    if token is None:
        raise AuthenticationError("Authentication is required.")
    return decode_access_token(token)


def require_roles(allowed_roles: Iterable[str]) -> Callable[[AuthenticatedUser], AuthenticatedUser]:
    """FastAPI dependency factory enforcing role-based access control."""
    allowed = frozenset(allowed_roles)
    invalid = allowed - VALID_ROLES
    if invalid:
        raise ValueError(f"Unknown roles in require_roles: {sorted(invalid)}")

    def _checker(user: AuthenticatedUser = Depends(require_auth)) -> AuthenticatedUser:
        if user.role not in allowed:
            raise AuthorizationError("You do not have permission to perform this action.")
        return user

    return _checker


def can_access_document(
    user: AuthenticatedUser,
    *,
    document_tenant_id: str,
    document_classification: str,
    document_department: str | None = None,
    grants: Iterable[tuple[str, str, str]] = (),
    required_permission: str = "read",
) -> bool:
    """Fail-closed RBAC + tenant-isolation check for a single document.

    Each grant tuple is (subject_type, subject_value, permission).
    """
    # 1. Hard tenant boundary — even admin cannot cross tenants.
    if user.tenant_id != document_tenant_id:
        return False

    # 2. Tenant admins have full access inside their own tenant.
    if user.role == "admin":
        return True

    # 3. Public documents inside the same tenant are readable by all authenticated users.
    if required_permission == "read" and document_classification == "public":
        return True

    # 4. Internal documents allow read for members of the same tenant.
    if required_permission == "read" and document_classification == "internal":
        return True

    # 5. Confidential/restricted documents or write/admin actions require explicit grant.
    permission_rank = {"read": 1, "write": 2, "admin": 3}
    needed_rank = permission_rank.get(required_permission)
    if needed_rank is None:
        return False

    for subject_type, subject_value, perm in grants:
        granted_rank = permission_rank.get(perm, 0)
        if granted_rank < needed_rank:
            continue
        if subject_type == "user" and subject_value == user.user_id:
            return True
        if subject_type == "role" and subject_value == user.role:
            return True
        if subject_type == "department" and user.department and subject_value == user.department:
            if document_department is None or document_department == user.department:
                return True

    return False
