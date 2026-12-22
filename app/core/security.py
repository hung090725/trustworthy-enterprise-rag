"""Authentication (JWT access/refresh, token rotation & revocation, scrypt, lockout), tenant isolation, and RBAC."""

from collections import deque
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
import base64
import hashlib
import hmac
import ipaddress
import secrets
import socket
import threading
import time
from urllib.parse import urlparse
import uuid

from fastapi import Depends, Header
import jwt
from jwt import InvalidTokenError

from app.core.config import settings
from app.core.exceptions import AuthenticationError, AuthorizationError

VALID_ROLES: frozenset[str] = frozenset(
    {
        "super_admin",
        "org_admin",
        "admin",
        "department_manager",
        "employee",
        "editor",
        "viewer",
        "auditor",
    }
)
_TENANT_ADMIN_ROLES: frozenset[str] = frozenset({"super_admin", "org_admin", "admin"})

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
    jti: str | None = field(default=None, compare=False)
    exp: int | None = field(default=None, compare=False)
    mfa_verified: bool = True
    project_tags: tuple[str, ...] = ()


class TokenRevocationStore:
    """Thread-safe store tracking revoked JWT IDs (jti) in memory + PostgreSQL when configured."""

    def __init__(self) -> None:
        self._revoked: dict[str, int] = {}
        self._lock = threading.Lock()

    def revoke(self, jti: str, exp_timestamp: int | None = None) -> None:
        if not jti:
            return
        now = int(time.time())
        ttl_exp = exp_timestamp if (exp_timestamp and exp_timestamp > now) else (now + 86400 * 7)
        with self._lock:
            self._prune_unlocked(now)
            self._revoked[jti] = ttl_exp
        self._persist_revocation(jti, ttl_exp)

    def is_revoked(self, jti: str | None) -> bool:
        if not jti:
            return False
        now = int(time.time())
        with self._lock:
            self._prune_unlocked(now)
            if jti in self._revoked:
                return True
        if self._check_db_revoked(jti, now):
            with self._lock:
                self._revoked[jti] = now + 3600
            return True
        return False

    def clear(self) -> None:
        with self._lock:
            self._revoked.clear()

    def _prune_unlocked(self, now: int) -> None:
        expired = [key for key, exp in self._revoked.items() if exp <= now]
        for key in expired:
            del self._revoked[key]

    @staticmethod
    def _persist_revocation(jti: str, expires_at: int) -> None:
        if not settings.database_url:
            return
        try:
            from sqlalchemy import text
            from app.db.session import get_session_factory

            SessionLocal = get_session_factory()
            with SessionLocal() as session:
                session.execute(
                    text(
                        "INSERT INTO revoked_tokens (jti, expires_at) VALUES (:jti, :exp) "
                        "ON CONFLICT (jti) DO UPDATE SET expires_at = EXCLUDED.expires_at"
                    ),
                    {"jti": jti, "exp": expires_at},
                )
                session.commit()
        except Exception:
            pass

    @staticmethod
    def _check_db_revoked(jti: str, now: int) -> bool:
        if not settings.database_url:
            return False
        try:
            from sqlalchemy import text
            from app.db.session import get_session_factory

            SessionLocal = get_session_factory()
            with SessionLocal() as session:
                row = session.execute(
                    text("SELECT expires_at FROM revoked_tokens WHERE jti = :jti"),
                    {"jti": jti},
                ).scalar_one_or_none()
                return row is not None and int(row) > now
        except Exception:
            return False


token_revocation_store = TokenRevocationStore()


class LoginProtectionGuard:
    """Brute-force protection: sliding-window login rate limit + temporary account lockout."""

    def __init__(
        self,
        *,
        max_attempts: int = 5,
        window_seconds: int = 300,
        lockout_seconds: int = 300,
        clock_fn: Callable[[], float] = time.monotonic,
    ) -> None:
        self.max_attempts = max_attempts
        self.window_seconds = window_seconds
        self.lockout_seconds = lockout_seconds
        self._clock = clock_fn
        self._failures: dict[str, deque[float]] = {}
        self._locked_until: dict[str, float] = {}
        self._lock = threading.Lock()

    def check_allowed(self, subject_key: str) -> None:
        """Raise AuthenticationError if the subject is currently locked out."""
        now = self._clock()
        if self._clock is time.monotonic and settings.redis_url:
            try:
                from app.core.distributed_store import get_distributed_store

                if get_distributed_store().get(f"lockout:{subject_key}") == "1":
                    raise AuthenticationError("Account temporarily locked due to repeated failed login attempts.")
            except AuthenticationError:
                raise
            except Exception:
                pass
        if self._clock is time.monotonic and settings.database_url:
            if self._db_is_locked(subject_key, now):
                raise AuthenticationError("Account temporarily locked due to repeated failed login attempts.")
        with self._lock:
            locked_until = self._locked_until.get(subject_key)
            if locked_until is not None:
                if now < locked_until:
                    raise AuthenticationError("Account temporarily locked due to repeated failed login attempts.")
                del self._locked_until[subject_key]

    def record_failure(self, subject_key: str) -> None:
        """Record a failed login attempt and lock out if threshold is reached."""
        now = self._clock()
        if self._clock is time.monotonic and settings.redis_url:
            try:
                from app.core.distributed_store import get_distributed_store

                store = get_distributed_store()
                fails = store.incr_with_ttl(f"login_fail:{subject_key}", self.window_seconds)
                if fails >= self.max_attempts:
                    store.set(f"lockout:{subject_key}", "1", ttl_seconds=self.lockout_seconds)
                    store.delete(f"login_fail:{subject_key}")
            except Exception:
                pass
        if self._clock is time.monotonic and settings.database_url:
            self._db_record_failure(subject_key, now)
        with self._lock:
            bucket = self._failures.setdefault(subject_key, deque())
            while bucket and (now - bucket[0]) > self.window_seconds:
                bucket.popleft()
            bucket.append(now)
            if len(bucket) >= self.max_attempts:
                self._locked_until[subject_key] = now + self.lockout_seconds
                bucket.clear()

    def record_success(self, subject_key: str) -> None:
        """Reset failure counters after a successful login."""
        if self._clock is time.monotonic and settings.redis_url:
            try:
                from app.core.distributed_store import get_distributed_store

                store = get_distributed_store()
                store.delete(f"login_fail:{subject_key}")
                store.delete(f"lockout:{subject_key}")
            except Exception:
                pass
        if self._clock is time.monotonic and settings.database_url:
            self._db_clear_subject(subject_key)
        with self._lock:
            self._failures.pop(subject_key, None)
            self._locked_until.pop(subject_key, None)

    def clear(self) -> None:
        with self._lock:
            self._failures.clear()
            self._locked_until.clear()

    @staticmethod
    def _db_is_locked(subject_key: str, now: float) -> bool:
        try:
            from sqlalchemy import text
            from app.db.session import get_session_factory

            SessionLocal = get_session_factory()
            with SessionLocal() as session:
                locked = session.execute(
                    text("SELECT locked_until FROM auth_login_attempts WHERE subject_key = :k"),
                    {"k": subject_key},
                ).scalar_one_or_none()
                return locked is not None and float(locked) > now
        except Exception:
            return False

    def _db_record_failure(self, subject_key: str, now: float) -> None:
        try:
            from sqlalchemy import text
            from app.db.session import get_session_factory

            SessionLocal = get_session_factory()
            with SessionLocal() as session:
                row = session.execute(
                    text("SELECT failure_count, window_started_at FROM auth_login_attempts WHERE subject_key = :k"),
                    {"k": subject_key},
                ).first()
                if row is None or (now - float(row[1])) > self.window_seconds:
                    count, w_start = 1, now
                else:
                    count, w_start = int(row[0]) + 1, float(row[1])
                locked_until = (now + self.lockout_seconds) if count >= self.max_attempts else None
                if locked_until is not None:
                    count = 0
                session.execute(
                    text(
                        "INSERT INTO auth_login_attempts (subject_key, failure_count, window_started_at, locked_until) "
                        "VALUES (:k, :c, :w, :l) "
                        "ON CONFLICT (subject_key) DO UPDATE SET failure_count = :c, window_started_at = :w, locked_until = :l"
                    ),
                    {"k": subject_key, "c": count, "w": w_start, "l": locked_until},
                )
                session.commit()
        except Exception:
            pass

    @staticmethod
    def _db_clear_subject(subject_key: str) -> None:
        try:
            from sqlalchemy import text
            from app.db.session import get_session_factory

            SessionLocal = get_session_factory()
            with SessionLocal() as session:
                session.execute(text("DELETE FROM auth_login_attempts WHERE subject_key = :k"), {"k": subject_key})
                session.commit()
        except Exception:
            pass


login_protection_guard = LoginProtectionGuard()


class ApiRateLimiter:
    """Sliding-window API rate limiter per client/route key."""

    def __init__(
        self,
        *,
        max_requests: int = 120,
        window_seconds: int = 60,
        clock_fn: Callable[[], float] = time.monotonic,
    ) -> None:
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._clock = clock_fn
        self._hits: dict[str, deque[float]] = {}
        self._lock = threading.Lock()

    def allow(self, key: str) -> bool:
        now = self._clock()
        if self._clock is time.monotonic and settings.redis_url:
            try:
                from app.core.distributed_store import get_distributed_store

                count = get_distributed_store().incr_with_ttl(f"rl:{key}", self.window_seconds)
                return count <= self.max_requests
            except Exception:
                pass
        if self._clock is time.monotonic and settings.database_url:
            db_res = self._db_allow(key, now)
            if db_res is not None:
                return db_res
        with self._lock:
            bucket = self._hits.setdefault(key, deque())
            while bucket and (now - bucket[0]) > self.window_seconds:
                bucket.popleft()
            if len(bucket) >= self.max_requests:
                return False
            bucket.append(now)
            return True

    def _db_allow(self, key: str, now: float) -> bool | None:
        try:
            from sqlalchemy import text
            from app.db.session import get_session_factory

            SessionLocal = get_session_factory()
            with SessionLocal() as session:
                row = session.execute(
                    text("SELECT hit_count, window_started_at FROM api_rate_limits WHERE rate_key = :k"),
                    {"k": key},
                ).first()
                if row is None or (now - float(row[1])) > self.window_seconds:
                    new_count, w_start = 1, now
                else:
                    if int(row[0]) >= self.max_requests:
                        return False
                    new_count, w_start = int(row[0]) + 1, float(row[1])
                session.execute(
                    text(
                        "INSERT INTO api_rate_limits (rate_key, hit_count, window_started_at) VALUES (:k, :c, :w) "
                        "ON CONFLICT (rate_key) DO UPDATE SET hit_count = :c, window_started_at = :w"
                    ),
                    {"k": key, "c": new_count, "w": w_start},
                )
                session.commit()
                return True
        except Exception:
            return None

    def clear(self) -> None:
        with self._lock:
            self._hits.clear()


api_rate_limiter = ApiRateLimiter()


@dataclass(frozen=True)
class ActiveSession:
    session_id: str
    user_id: str
    tenant_id: str
    role: str
    jti: str
    issued_at: int
    expires_at: int


class SessionRegistry:
    """Tracks active user sessions and supports listing & revoking all sessions for a user."""

    def __init__(self) -> None:
        self._sessions: dict[str, ActiveSession] = {}
        self._lock = threading.Lock()

    def register(self, user: AuthenticatedUser) -> ActiveSession:
        now = int(time.time())
        jti = user.jti or str(uuid.uuid4())
        exp = user.exp or (now + 3600)
        sess = ActiveSession(
            session_id=jti,
            user_id=user.user_id,
            tenant_id=user.tenant_id,
            role=user.role,
            jti=jti,
            issued_at=now,
            expires_at=exp,
        )
        with self._lock:
            self._sessions[jti] = sess
        self._db_register(sess)
        return sess

    def list_for_user(self, user_id: str, tenant_id: str) -> list[ActiveSession]:
        now = int(time.time())
        db_sessions = self._db_list_for_user(user_id, tenant_id, now)
        if db_sessions is not None:
            return [s for s in db_sessions if not token_revocation_store.is_revoked(s.jti)]
        with self._lock:
            return [
                s
                for s in self._sessions.values()
                if s.user_id == user_id
                and s.tenant_id == tenant_id
                and s.expires_at > now
                and not token_revocation_store.is_revoked(s.jti)
            ]

    def revoke_all_for_user(self, user_id: str, tenant_id: str) -> int:
        count = 0
        db_sessions = self._db_list_for_user(user_id, tenant_id, 0)
        if db_sessions:
            for s in db_sessions:
                token_revocation_store.revoke(s.jti, s.expires_at)
                count += 1
            self._db_delete_for_user(user_id, tenant_id)
        with self._lock:
            for jti, s in list(self._sessions.items()):
                if s.user_id == user_id and s.tenant_id == tenant_id:
                    token_revocation_store.revoke(jti, s.expires_at)
                    del self._sessions[jti]
                    if not db_sessions:
                        count += 1
        return count

    @staticmethod
    def _db_register(sess: ActiveSession) -> None:
        if not settings.database_url:
            return
        try:
            from sqlalchemy import text
            from app.db.session import get_session_factory

            SessionLocal = get_session_factory()
            with SessionLocal() as session:
                session.execute(
                    text(
                        "INSERT INTO auth_sessions (session_id, user_id, tenant_id, role, jti, issued_at, expires_at) "
                        "VALUES (:sid, :uid, :tid, :role, :jti, :iat, :exp) "
                        "ON CONFLICT (session_id) DO UPDATE SET expires_at = EXCLUDED.expires_at"
                    ),
                    {
                        "sid": sess.session_id,
                        "uid": sess.user_id,
                        "tid": sess.tenant_id,
                        "role": sess.role,
                        "jti": sess.jti,
                        "iat": sess.issued_at,
                        "exp": sess.expires_at,
                    },
                )
                session.commit()
        except Exception:
            pass

    @staticmethod
    def _db_list_for_user(user_id: str, tenant_id: str, now: int) -> list[ActiveSession] | None:
        if not settings.database_url:
            return None
        try:
            from sqlalchemy import text
            from app.db.session import get_session_factory

            SessionLocal = get_session_factory()
            with SessionLocal() as session:
                rows = session.execute(
                    text(
                        "SELECT session_id, user_id, tenant_id, role, jti, issued_at, expires_at "
                        "FROM auth_sessions WHERE user_id = :uid AND tenant_id = :tid AND expires_at > :now"
                    ),
                    {"uid": user_id, "tid": tenant_id, "now": now},
                ).all()
                return [
                    ActiveSession(
                        session_id=r[0],
                        user_id=r[1],
                        tenant_id=r[2],
                        role=r[3],
                        jti=r[4],
                        issued_at=int(r[5]),
                        expires_at=int(r[6]),
                    )
                    for r in rows
                ]
        except Exception:
            return None

    @staticmethod
    def _db_delete_for_user(user_id: str, tenant_id: str) -> None:
        if not settings.database_url:
            return
        try:
            from sqlalchemy import text
            from app.db.session import get_session_factory

            SessionLocal = get_session_factory()
            with SessionLocal() as session:
                session.execute(
                    text("DELETE FROM auth_sessions WHERE user_id = :uid AND tenant_id = :tid"),
                    {"uid": user_id, "tid": tenant_id},
                )
                session.commit()
        except Exception:
            pass

    def clear(self) -> None:
        with self._lock:
            self._sessions.clear()


session_registry = SessionRegistry()


class PasswordResetStore:
    """Single-use, time-bounded SHA-256 hashed password-reset token store (memory + PostgreSQL)."""

    def __init__(self, *, ttl_seconds: int = 900) -> None:
        self.ttl_seconds = ttl_seconds
        self._tokens: dict[str, tuple[str, str, int, bool]] = {}
        self._lock = threading.Lock()

    def create_token(self, user_id: str, tenant_id: str) -> str:
        raw_token = secrets.token_urlsafe(32)
        digest = hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
        exp = int(time.time()) + self.ttl_seconds
        with self._lock:
            self._tokens[digest] = (user_id, tenant_id, exp, False)
        self._db_insert(digest, user_id, tenant_id, exp)
        return raw_token

    def consume_token(self, raw_token: str) -> tuple[str, str]:
        if not raw_token or not raw_token.strip():
            raise AuthenticationError("Invalid or expired password reset token.")
        digest = hashlib.sha256(raw_token.strip().encode("utf-8")).hexdigest()
        now = int(time.time())
        db_res = self._db_consume(digest, now)
        if db_res is not None:
            return db_res
        with self._lock:
            entry = self._tokens.get(digest)
            if entry is None:
                raise AuthenticationError("Invalid or expired password reset token.")
            user_id, tenant_id, exp, used = entry
            if used or exp <= now:
                raise AuthenticationError("Invalid or expired password reset token.")
            self._tokens[digest] = (user_id, tenant_id, exp, True)
            return user_id, tenant_id

    def clear(self) -> None:
        with self._lock:
            self._tokens.clear()

    @staticmethod
    def _db_insert(digest: str, user_id: str, tenant_id: str, exp: int) -> None:
        if not settings.database_url:
            return
        try:
            from sqlalchemy import text
            from app.db.session import get_session_factory

            SessionLocal = get_session_factory()
            with SessionLocal() as session:
                session.execute(
                    text(
                        "INSERT INTO password_reset_tokens (token_digest, user_id, tenant_id, expires_at, used) "
                        "VALUES (:d, :u, :t, :e, FALSE)"
                    ),
                    {"d": digest, "u": user_id, "t": tenant_id, "e": exp},
                )
                session.commit()
        except Exception:
            pass

    @staticmethod
    def _db_consume(digest: str, now: int) -> tuple[str, str] | None:
        if not settings.database_url:
            return None
        try:
            from sqlalchemy import text
            from app.db.session import get_session_factory

            SessionLocal = get_session_factory()
            with SessionLocal() as session:
                row = session.execute(
                    text("SELECT user_id, tenant_id, expires_at, used FROM password_reset_tokens WHERE token_digest = :d"),
                    {"d": digest},
                ).first()
                if row is None:
                    return None
                user_id, tenant_id, exp, used = row[0], row[1], int(row[2]), bool(row[3])
                if used or exp <= now:
                    raise AuthenticationError("Invalid or expired password reset token.")
                session.execute(
                    text("UPDATE password_reset_tokens SET used = TRUE WHERE token_digest = :d"),
                    {"d": digest},
                )
                session.commit()
                return str(user_id), str(tenant_id)
        except AuthenticationError:
            raise
        except Exception:
            return None


password_reset_store = PasswordResetStore()


def validate_external_url(url: str, *, allow_http: bool = False) -> str:
    """Block SSRF by rejecting non-HTTP(S) schemes, loopback, private, link-local, and metadata IPs."""
    parsed = urlparse(url.strip())
    allowed_schemes = {"https", "http"} if allow_http else {"https"}
    if parsed.scheme.lower() not in allowed_schemes or not parsed.hostname:
        raise AuthorizationError("External URL scheme or host is not permitted.")

    hostname = parsed.hostname.strip().lower()
    if hostname in {"localhost", "127.0.0.1", "::1", "metadata.google.internal"}:
        raise AuthorizationError("Access to internal or metadata hosts is blocked (SSRF guard).")

    def _check_ip(ip_str: str) -> None:
        ip_obj = ipaddress.ip_address(ip_str)
        if (
            ip_obj.is_private
            or ip_obj.is_loopback
            or ip_obj.is_link_local
            or ip_obj.is_multicast
            or ip_obj.is_reserved
            or ip_obj.is_unspecified
        ):
            raise AuthorizationError("Target IP address is in a restricted range (SSRF guard).")

    try:
        _check_ip(hostname)
    except ValueError:
        try:
            infos = socket.getaddrinfo(hostname, None)
            for info in infos:
                _check_ip(str(info[4][0]))
        except socket.gaierror as exc:
            raise AuthorizationError("Could not safely resolve external hostname.") from exc

    return parsed.geturl()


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


def _create_jwt(
    *,
    user_id: str,
    tenant_id: str,
    role: str,
    department: str | None,
    email: str | None,
    token_type: str,
    expires_delta: timedelta,
    secret_key: str | None = None,
) -> str:
    if not user_id.strip():
        raise ValueError("user_id must not be empty.")
    if not tenant_id.strip():
        raise ValueError("tenant_id must not be empty.")
    if role not in VALID_ROLES:
        raise ValueError(f"Invalid role '{role}'. Must be one of: {sorted(VALID_ROLES)}")

    key = _require_jwt_secret(secret_key)
    now = datetime.now(timezone.utc)
    payload = {
        "sub": user_id,
        "tenant_id": tenant_id,
        "role": role,
        "department": department,
        "email": email,
        "token_type": token_type,
        "jti": str(uuid.uuid4()),
        "iss": settings.jwt_issuer,
        "aud": settings.jwt_audience,
        "iat": int(now.timestamp()),
        "exp": int((now + expires_delta).timestamp()),
    }
    return jwt.encode(payload, key, algorithm=settings.jwt_algorithm)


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
    """Create a short-lived signed JWT access token bound to a single tenant and role."""
    ttl = expires_minutes if expires_minutes is not None else settings.jwt_access_token_expire_minutes
    return _create_jwt(
        user_id=user_id,
        tenant_id=tenant_id,
        role=role,
        department=department,
        email=email,
        token_type="access",
        expires_delta=timedelta(minutes=ttl),
        secret_key=secret_key,
    )


def create_refresh_token(
    *,
    user_id: str,
    tenant_id: str,
    role: str,
    department: str | None = None,
    email: str | None = None,
    expires_days: int = 7,
    secret_key: str | None = None,
) -> str:
    """Create a signed JWT refresh token with unique jti for rotation & revocation."""
    return _create_jwt(
        user_id=user_id,
        tenant_id=tenant_id,
        role=role,
        department=department,
        email=email,
        token_type="refresh",
        expires_delta=timedelta(days=expires_days),
        secret_key=secret_key,
    )


def _decode_jwt(
    token: str,
    *,
    expected_type: str,
    secret_key: str | None = None,
) -> AuthenticatedUser:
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

    tok_type = str(payload.get("token_type", "access")).strip()
    if tok_type != expected_type:
        raise AuthenticationError("Invalid token type.")

    jti = payload.get("jti")
    if jti is not None and token_revocation_store.is_revoked(str(jti)):
        raise AuthenticationError("Authentication token has been revoked.")

    user_id = str(payload.get("sub", "")).strip()
    tenant_id = str(payload.get("tenant_id", "")).strip()
    role = str(payload.get("role", "")).strip()

    if not user_id or not tenant_id or role not in VALID_ROLES:
        raise AuthenticationError("Authentication token claims are invalid.")

    department = payload.get("department")
    email = payload.get("email")
    exp = payload.get("exp")
    return AuthenticatedUser(
        user_id=user_id,
        tenant_id=tenant_id,
        role=role,
        department=str(department) if department is not None else None,
        email=str(email) if email is not None else None,
        jti=str(jti) if jti is not None else None,
        exp=int(exp) if exp is not None else None,
    )


def decode_access_token(token: str, *, secret_key: str | None = None) -> AuthenticatedUser:
    """Decode and strictly verify a JWT access token (including revocation check)."""
    return _decode_jwt(token, expected_type="access", secret_key=secret_key)


def decode_refresh_token(token: str, *, secret_key: str | None = None) -> AuthenticatedUser:
    """Decode and strictly verify a JWT refresh token (including revocation check)."""
    return _decode_jwt(token, expected_type="refresh", secret_key=secret_key)


def rotate_refresh_token(
    refresh_token: str,
    *,
    secret_key: str | None = None,
) -> tuple[str, str, AuthenticatedUser]:
    """Revoke old refresh token and mint a fresh (access_token, refresh_token) pair."""
    user = decode_refresh_token(refresh_token, secret_key=secret_key)
    if user.jti:
        token_revocation_store.revoke(user.jti, user.exp)
    new_access = create_access_token(
        user_id=user.user_id,
        tenant_id=user.tenant_id,
        role=user.role,
        department=user.department,
        email=user.email,
        secret_key=secret_key,
    )
    new_refresh = create_refresh_token(
        user_id=user.user_id,
        tenant_id=user.tenant_id,
        role=user.role,
        department=user.department,
        email=user.email,
        secret_key=secret_key,
    )
    return new_access, new_refresh, user


def revoke_token(token: str, *, expected_type: str = "access", secret_key: str | None = None) -> None:
    """Revoke an active access or refresh token by jti."""
    user = _decode_jwt(token, expected_type=expected_type, secret_key=secret_key)
    if user.jti:
        token_revocation_store.revoke(user.jti, user.exp)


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
    require_mfa_for_restricted: bool = True,
    required_project_tag: str | None = None,
) -> bool:
    """Fail-closed RBAC + ABAC + tenant-isolation check for a single document."""
    # 1. Hard tenant boundary — even super_admin/admin cannot cross tenants.
    if user.tenant_id != document_tenant_id:
        return False

    # 1b. ABAC attribute checks: restricted docs require MFA; project-tagged docs require matching project tag.
    if require_mfa_for_restricted and document_classification == "restricted" and not user.mfa_verified:
        return False
    if required_project_tag and required_project_tag not in user.project_tags and user.role not in _TENANT_ADMIN_ROLES:
        return False

    # 2. Tenant admins have full access inside their own tenant.
    if user.role in _TENANT_ADMIN_ROLES:
        return True

    # 3. Department managers can read documents belonging to their own department (except restricted).
    if (
        user.role == "department_manager"
        and required_permission == "read"
        and user.department
        and document_department == user.department
        and document_classification != "restricted"
    ):
        return True

    # 4. Public & company-wide internal documents inside the same tenant are readable by authenticated users.
    #    Department-restricted documents must be classified as 'confidential' or 'restricted'.
    if required_permission == "read" and document_classification in {"public", "internal"}:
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


def resolve_user_permissions(session, user: AuthenticatedUser) -> set[str]:
    """Resolve dynamic permissions from (user_roles -> role_permissions -> permissions) with safe role fallback."""
    _DEFAULT_PERMS: dict[str, set[str]] = {
        "super_admin": {"*"},
        "org_admin": {"documents:*", "users:read", "audit:read", "eval:run"},
        "admin": {"documents:*", "users:read", "audit:read", "eval:run"},
        "department_manager": {"documents:read_dept", "rag:ask", "documents:write"},
        "employee": {"documents:read_public_internal", "rag:ask", "documents:write"},
        "viewer": {"documents:read_public_internal", "rag:ask"},
        "auditor": {"audit:read", "eval:read", "metrics:read"},
    }
    try:
        from sqlalchemy import select
        from app.db.models import Permission, RolePermission, UserRole

        uid = uuid.UUID(user.user_id)
        tid = uuid.UUID(user.tenant_id)
        rows = session.execute(
            select(Permission.code)
            .join(RolePermission, RolePermission.permission_id == Permission.id)
            .join(UserRole, UserRole.role_id == RolePermission.role_id)
            .where(UserRole.user_id == uid, UserRole.tenant_id == tid)
        ).scalars().all()
        if rows:
            return set(rows)
    except Exception:
        pass
    return set(_DEFAULT_PERMS.get(user.role, set()))
