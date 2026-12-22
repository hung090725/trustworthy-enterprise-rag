"""Object Storage abstraction supporting Local disk and S3-compatible stores (MinIO/AWS S3/R2).

Uses httpx + AWS Signature V4 (stdlib hmac/hashlib) so horizontal API replicas and
external ingestion workers share raw uploaded files without needing boto3.
"""

from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import hmac
from pathlib import Path
from typing import Protocol
from urllib.parse import quote, urlparse

import httpx

from app.core.config import settings


class ObjectStorageError(RuntimeError):
    """Raised when reading or writing an object in Object Storage fails."""


class ObjectStorage(Protocol):
    """Abstract storage interface for raw uploaded enterprise documents."""

    def put_bytes(self, object_key: str, data: bytes, *, content_type: str = "application/octet-stream") -> str: ...
    def get_bytes(self, object_key: str) -> bytes: ...
    def delete(self, object_key: str) -> None: ...
    def exists(self, object_key: str) -> bool: ...


def _sanitize_key(object_key: str) -> str:
    clean = object_key.replace("\\", "/").lstrip("/")
    if not clean or ".." in clean.split("/"):
        raise ObjectStorageError(f"Unsafe object key rejected: {object_key!r}")
    return clean


class LocalObjectStorage:
    """Local filesystem object storage confined strictly under root_dir."""

    def __init__(self, root_dir: Path | None = None) -> None:
        self.root_dir = (root_dir or Path(settings.upload_storage_dir)).resolve()

    def _resolve(self, object_key: str) -> Path:
        clean = _sanitize_key(object_key)
        target = (self.root_dir / clean).resolve()
        if not target.is_relative_to(self.root_dir):
            raise ObjectStorageError("Path traversal outside object storage root rejected.")
        return target

    def put_bytes(self, object_key: str, data: bytes, *, content_type: str = "application/octet-stream") -> str:
        target = self._resolve(object_key)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        return _sanitize_key(object_key)

    def get_bytes(self, object_key: str) -> bytes:
        target = self._resolve(object_key)
        if not target.exists():
            raise ObjectStorageError(f"Object not found: {object_key}")
        return target.read_bytes()

    def delete(self, object_key: str) -> None:
        target = self._resolve(object_key)
        if target.exists():
            target.unlink()

    def exists(self, object_key: str) -> bool:
        return self._resolve(object_key).exists()


class S3ObjectStorage:
    """S3-compatible Object Storage client using AWS SigV4 over httpx."""

    def __init__(
        self,
        *,
        endpoint_url: str,
        bucket: str,
        access_key_id: str,
        secret_access_key: str,
        region: str = "us-east-1",
        http_client: httpx.Client | None = None,
    ) -> None:
        self.endpoint_url = endpoint_url.strip().rstrip("/")
        parsed = urlparse(self.endpoint_url)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            raise ValueError("S3_ENDPOINT_URL must be an absolute HTTP(S) URL.")
        self.host = parsed.netloc
        self.bucket = bucket.strip().strip("/")
        self.access_key_id = access_key_id.strip()
        self.secret_access_key = secret_access_key.strip()
        self.region = region.strip() or "us-east-1"
        if not self.bucket or not self.access_key_id or not self.secret_access_key:
            raise ValueError("S3_BUCKET, S3_ACCESS_KEY_ID, and S3_SECRET_ACCESS_KEY are required.")
        self._client = http_client or httpx.Client(timeout=30.0, trust_env=False)

    @staticmethod
    def _sign(key: bytes, msg: str) -> bytes:
        return hmac.new(key, msg.encode("utf-8"), hashlib.sha256).digest()

    def _sigv4_headers(self, method: str, object_key: str, payload: bytes, *, content_type: str = "") -> dict[str, str]:
        clean_key = _sanitize_key(object_key)
        now = datetime.now(timezone.utc)
        amz_date = now.strftime("%Y%m%dT%H%M%SZ")
        date_stamp = now.strftime("%Y%m%d")
        payload_hash = hashlib.sha256(payload).hexdigest()
        canonical_uri = "/" + quote(f"{self.bucket}/{clean_key}", safe="/-_.~")

        headers_map = {
            "host": self.host,
            "x-amz-content-sha256": payload_hash,
            "x-amz-date": amz_date,
        }
        if content_type:
            headers_map["content-type"] = content_type

        signed_keys = sorted(headers_map.keys())
        canonical_headers = "".join(f"{k}:{headers_map[k]}\n" for k in signed_keys)
        signed_headers = ";".join(signed_keys)
        canonical_request = "\n".join(
            [method.upper(), canonical_uri, "", canonical_headers, signed_headers, payload_hash]
        )

        scope = f"{date_stamp}/{self.region}/s3/aws4_request"
        string_to_sign = "\n".join(
            [
                "AWS4-HMAC-SHA256",
                amz_date,
                scope,
                hashlib.sha256(canonical_request.encode("utf-8")).hexdigest(),
            ]
        )
        k_date = self._sign(("AWS4" + self.secret_access_key).encode("utf-8"), date_stamp)
        k_region = self._sign(k_date, self.region)
        k_service = self._sign(k_region, "s3")
        k_signing = self._sign(k_service, "aws4_request")
        signature = hmac.new(k_signing, string_to_sign.encode("utf-8"), hashlib.sha256).hexdigest()

        out = {
            "x-amz-date": amz_date,
            "x-amz-content-sha256": payload_hash,
            "Authorization": (
                f"AWS4-HMAC-SHA256 Credential={self.access_key_id}/{scope}, "
                f"SignedHeaders={signed_headers}, Signature={signature}"
            ),
        }
        if content_type:
            out["Content-Type"] = content_type
        return out

    def _url(self, object_key: str) -> str:
        clean_key = _sanitize_key(object_key)
        return f"{self.endpoint_url}/{quote(self.bucket, safe='')}/{quote(clean_key, safe='/-_.~')}"

    def put_bytes(self, object_key: str, data: bytes, *, content_type: str = "application/octet-stream") -> str:
        headers = self._sigv4_headers("PUT", object_key, data, content_type=content_type)
        resp = self._client.put(self._url(object_key), content=data, headers=headers)
        if resp.status_code not in {200, 201, 204}:
            raise ObjectStorageError(f"S3 PUT failed (HTTP {resp.status_code}).")
        return _sanitize_key(object_key)

    def get_bytes(self, object_key: str) -> bytes:
        headers = self._sigv4_headers("GET", object_key, b"")
        resp = self._client.get(self._url(object_key), headers=headers)
        if resp.status_code != 200:
            raise ObjectStorageError(f"S3 GET failed (HTTP {resp.status_code}).")
        return resp.content

    def delete(self, object_key: str) -> None:
        headers = self._sigv4_headers("DELETE", object_key, b"")
        resp = self._client.delete(self._url(object_key), headers=headers)
        if resp.status_code not in {200, 202, 204, 404}:
            raise ObjectStorageError(f"S3 DELETE failed (HTTP {resp.status_code}).")

    def exists(self, object_key: str) -> bool:
        headers = self._sigv4_headers("HEAD", object_key, b"")
        resp = self._client.head(self._url(object_key), headers=headers)
        return resp.status_code == 200


def get_object_storage() -> ObjectStorage:
    """Return S3ObjectStorage when OBJECT_STORAGE_BACKEND=s3, otherwise LocalObjectStorage."""
    if settings.object_storage_backend == "s3":
        return S3ObjectStorage(
            endpoint_url=settings.s3_endpoint_url,
            bucket=settings.s3_bucket,
            access_key_id=settings.s3_access_key_id,
            secret_access_key=settings.s3_secret_access_key,
            region=settings.s3_region,
        )
    return LocalObjectStorage()
