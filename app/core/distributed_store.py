"""Distributed Key-Value & Queue backend (Valkey/Redis RESP2) with thread-safe in-memory fallback.

Zero external dependencies: implements standard RESP2 over TCP/TLS so the platform
scales horizontally across multiple Uvicorn/FastAPI workers behind a load balancer
without requiring extra client packages.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
import logging
import socket
import ssl
import threading
import time
from typing import Protocol
from urllib.parse import unquote, urlparse

from app.core.config import settings

logger = logging.getLogger(__name__)


class DistributedStoreError(RuntimeError):
    """Raised when a distributed Valkey/Redis operation fails."""


class KeyValueStore(Protocol):
    """Protocol shared by Valkey/Redis and in-memory fallback stores."""

    def ping(self) -> bool: ...
    def get(self, key: str) -> str | None: ...
    def set(self, key: str, value: str, *, ttl_seconds: int | None = None) -> None: ...
    def delete(self, key: str) -> None: ...
    def incr_with_ttl(self, key: str, ttl_seconds: int) -> int: ...
    def lpush(self, key: str, value: str) -> int: ...
    def rpop(self, key: str) -> str | None: ...
    def llen(self, key: str) -> int: ...


@dataclass
class _MemItem:
    value: str
    expires_at: float | None


class InMemoryKeyValueStore:
    """Thread-safe local fallback when REDIS_URL is not configured."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._kv: dict[str, _MemItem] = {}
        self._lists: dict[str, deque[str]] = {}

    def ping(self) -> bool:
        return True

    def get(self, key: str) -> str | None:
        now = time.monotonic()
        with self._lock:
            item = self._kv.get(key)
            if item is None:
                return None
            if item.expires_at is not None and item.expires_at <= now:
                del self._kv[key]
                return None
            return item.value

    def set(self, key: str, value: str, *, ttl_seconds: int | None = None) -> None:
        exp = (time.monotonic() + max(1, ttl_seconds)) if ttl_seconds is not None else None
        with self._lock:
            self._kv[key] = _MemItem(value=value, expires_at=exp)

    def delete(self, key: str) -> None:
        with self._lock:
            self._kv.pop(key, None)
            self._lists.pop(key, None)

    def incr_with_ttl(self, key: str, ttl_seconds: int) -> int:
        now = time.monotonic()
        with self._lock:
            item = self._kv.get(key)
            if item is None or (item.expires_at is not None and item.expires_at <= now):
                new_val = 1
                self._kv[key] = _MemItem(value="1", expires_at=now + max(1, ttl_seconds))
                return new_val
            new_val = int(item.value) + 1
            self._kv[key] = _MemItem(value=str(new_val), expires_at=item.expires_at)
            return new_val

    def lpush(self, key: str, value: str) -> int:
        with self._lock:
            q = self._lists.setdefault(key, deque())
            q.appendleft(value)
            return len(q)

    def rpop(self, key: str) -> str | None:
        with self._lock:
            q = self._lists.get(key)
            if not q:
                return None
            return q.pop()

    def llen(self, key: str) -> int:
        with self._lock:
            q = self._lists.get(key)
            return len(q) if q else 0

    def clear(self) -> None:
        with self._lock:
            self._kv.clear()
            self._lists.clear()


class RespRedisClient:
    """Thread-safe RESP2 client for Valkey/Redis over TCP or TLS (redis:// / rediss://)."""

    def __init__(self, url: str, *, timeout_seconds: float = 2.5) -> None:
        parsed = urlparse(url)
        if parsed.scheme not in {"redis", "rediss"} or not parsed.hostname:
            raise ValueError("REDIS_URL must start with redis:// or rediss:// and include a hostname.")
        self.host = parsed.hostname
        self.port = parsed.port or 6379
        self.use_tls = parsed.scheme == "rediss"
        self.username = unquote(parsed.username) if parsed.username else None
        self.password = unquote(parsed.password) if parsed.password else None
        db_str = (parsed.path or "/0").lstrip("/") or "0"
        self.db = int(db_str)
        self.timeout_seconds = timeout_seconds
        self._lock = threading.Lock()

    @staticmethod
    def _encode_command(*args: str | int) -> bytes:
        parts = [f"*{len(args)}\r\n".encode("ascii")]
        for arg in args:
            raw = str(arg).encode("utf-8")
            parts.append(f"${len(raw)}\r\n".encode("ascii") + raw + b"\r\n")
        return b"".join(parts)

    @staticmethod
    def _read_line(sock_file) -> bytes:
        line = sock_file.readline()
        if not line:
            raise DistributedStoreError("Unexpected EOF from Valkey/Redis.")
        return line[:-2] if line.endswith(b"\r\n") else line.rstrip(b"\n")

    @classmethod
    def _read_reply(cls, sock_file):
        prefix = sock_file.read(1)
        if not prefix:
            raise DistributedStoreError("Empty reply from Valkey/Redis.")
        if prefix == b"+":
            return cls._read_line(sock_file).decode("utf-8", errors="replace")
        if prefix == b"-":
            err = cls._read_line(sock_file).decode("utf-8", errors="replace")
            raise DistributedStoreError(f"Valkey/Redis error: {err}")
        if prefix == b":":
            return int(cls._read_line(sock_file))
        if prefix == b"$":
            length = int(cls._read_line(sock_file))
            if length == -1:
                return None
            data = sock_file.read(length)
            sock_file.read(2)  # trailing CRLF
            return data.decode("utf-8", errors="replace")
        if prefix == b"*":
            count = int(cls._read_line(sock_file))
            if count == -1:
                return None
            return [cls._read_reply(sock_file) for _ in range(count)]
        raise DistributedStoreError(f"Unsupported RESP prefix: {prefix!r}")

    def execute(self, *args: str | int):
        with self._lock:
            raw_sock = socket.create_connection((self.host, self.port), timeout=self.timeout_seconds)
            sock = (
                ssl.create_default_context().wrap_socket(raw_sock, server_hostname=self.host)
                if self.use_tls
                else raw_sock
            )
            try:
                sock.settimeout(self.timeout_seconds)
                sock_file = sock.makefile("rb")
                if self.password:
                    if self.username:
                        sock.sendall(self._encode_command("AUTH", self.username, self.password))
                    else:
                        sock.sendall(self._encode_command("AUTH", self.password))
                    self._read_reply(sock_file)
                if self.db:
                    sock.sendall(self._encode_command("SELECT", self.db))
                    self._read_reply(sock_file)
                sock.sendall(self._encode_command(*args))
                return self._read_reply(sock_file)
            finally:
                try:
                    sock.close()
                except OSError:
                    pass

    def ping(self) -> bool:
        try:
            return self.execute("PING") == "PONG"
        except Exception:
            return False

    def get(self, key: str) -> str | None:
        res = self.execute("GET", key)
        return str(res) if res is not None else None

    def set(self, key: str, value: str, *, ttl_seconds: int | None = None) -> None:
        if ttl_seconds is not None:
            self.execute("SET", key, value, "EX", max(1, int(ttl_seconds)))
        else:
            self.execute("SET", key, value)

    def delete(self, key: str) -> None:
        self.execute("DEL", key)

    def incr_with_ttl(self, key: str, ttl_seconds: int) -> int:
        val = int(self.execute("INCR", key))
        if val == 1:
            self.execute("EXPIRE", key, max(1, int(ttl_seconds)))
        return val

    def lpush(self, key: str, value: str) -> int:
        return int(self.execute("LPUSH", key, value))

    def rpop(self, key: str) -> str | None:
        res = self.execute("RPOP", key)
        return str(res) if res is not None else None

    def llen(self, key: str) -> int:
        return int(self.execute("LLEN", key))


_fallback_store = InMemoryKeyValueStore()
_redis_store: RespRedisClient | None = None
_redis_url_cached: str | None = None


def get_distributed_store() -> KeyValueStore:
    """Return Valkey/Redis client when REDIS_URL is set, otherwise thread-safe in-memory store."""
    global _redis_store, _redis_url_cached
    url = (settings.redis_url or "").strip()
    if not url:
        return _fallback_store
    if _redis_store is None or _redis_url_cached != url:
        _redis_store = RespRedisClient(url)
        _redis_url_cached = url
    return _redis_store
