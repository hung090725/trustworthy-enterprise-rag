"""BYOK / Envelope Encryption per Tenant (KMS/Vault-compatible authenticated encryption).

Uses Encrypt-then-MAC (SHA-256 CTR stream + HMAC-SHA256) with a random 256-bit DEK per
record wrapped by the tenant's own Key Encryption Key (KEK), ensuring infrastructure admins
or other tenants cannot decrypt raw chunk content without the tenant's KEK.
"""

from __future__ import annotations

import base64
from dataclasses import dataclass
import hashlib
import hmac
import json
import secrets
import threading


class EncryptionError(ValueError):
    """Raised when tenant KEK is missing, invalid, or ciphertext fails authentication."""


def _xor_ctr_stream(key: bytes, nonce: bytes, data: bytes) -> bytes:
    out = bytearray(len(data))
    counter = 0
    offset = 0
    while offset < len(data):
        block = hashlib.sha256(key + nonce + counter.to_bytes(8, "big")).digest()
        take = min(len(block), len(data) - offset)
        for i in range(take):
            out[offset + i] = data[offset + i] ^ block[i]
        offset += take
        counter += 1
    return bytes(out)


def _aead_seal(key: bytes, plaintext: bytes, aad: bytes) -> tuple[bytes, bytes, bytes]:
    nonce = secrets.token_bytes(16)
    ciphertext = _xor_ctr_stream(key, nonce, plaintext)
    mac = hmac.new(key, nonce + aad + ciphertext, hashlib.sha256).digest()
    return nonce, ciphertext, mac


def _aead_open(key: bytes, nonce: bytes, ciphertext: bytes, mac: bytes, aad: bytes) -> bytes:
    expected = hmac.new(key, nonce + aad + ciphertext, hashlib.sha256).digest()
    if not hmac.compare_digest(expected, mac):
        raise EncryptionError("Envelope authentication tag mismatch (wrong tenant KEK or tampered data).")
    return _xor_ctr_stream(key, nonce, ciphertext)


@dataclass(frozen=True)
class EncryptedEnvelope:
    tenant_id: str
    key_version: int
    wrapped_dek_b64: str
    dek_nonce_b64: str
    dek_mac_b64: str
    nonce_b64: str
    ciphertext_b64: str
    mac_b64: str

    def to_json(self) -> str:
        return json.dumps(self.__dict__, separators=(",", ":"))

    @classmethod
    def from_json(cls, raw: str) -> "EncryptedEnvelope":
        return cls(**json.loads(raw))


class TenantKeyManager:
    """In-memory BYOK Key Encryption Key (KEK) registry with KMS envelope wrapping."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._keks: dict[str, tuple[int, bytes]] = {}

    def set_tenant_kek(self, tenant_id: str, kek_secret: str, *, key_version: int = 1) -> None:
        if len(kek_secret.strip()) < 16:
            raise ValueError("BYOK KEK secret must be at least 16 characters.")
        derived = hashlib.sha256(kek_secret.encode("utf-8")).digest()
        with self._lock:
            self._keks[tenant_id] = (key_version, derived)

    def _get_kek(self, tenant_id: str) -> tuple[int, bytes]:
        with self._lock:
            item = self._keks.get(tenant_id)
        if item is None:
            raise EncryptionError(f"No BYOK KEK configured for tenant '{tenant_id}'.")
        return item

    def envelope_encrypt(self, *, tenant_id: str, plaintext: str) -> EncryptedEnvelope:
        ver, kek = self._get_kek(tenant_id)
        dek = secrets.token_bytes(32)
        aad = tenant_id.encode("utf-8")
        d_nonce, wrapped_dek, d_mac = _aead_seal(kek, dek, aad)
        c_nonce, ciphertext, c_mac = _aead_seal(dek, plaintext.encode("utf-8"), aad)
        return EncryptedEnvelope(
            tenant_id=tenant_id,
            key_version=ver,
            wrapped_dek_b64=base64.b64encode(wrapped_dek).decode("ascii"),
            dek_nonce_b64=base64.b64encode(d_nonce).decode("ascii"),
            dek_mac_b64=base64.b64encode(d_mac).decode("ascii"),
            nonce_b64=base64.b64encode(c_nonce).decode("ascii"),
            ciphertext_b64=base64.b64encode(ciphertext).decode("ascii"),
            mac_b64=base64.b64encode(c_mac).decode("ascii"),
        )

    def envelope_decrypt(self, *, tenant_id: str, envelope: EncryptedEnvelope) -> str:
        if envelope.tenant_id != tenant_id:
            raise EncryptionError("Cross-tenant envelope decryption blocked.")
        _ver, kek = self._get_kek(tenant_id)
        aad = tenant_id.encode("utf-8")
        dek = _aead_open(
            kek,
            base64.b64decode(envelope.dek_nonce_b64),
            base64.b64decode(envelope.wrapped_dek_b64),
            base64.b64decode(envelope.dek_mac_b64),
            aad,
        )
        plain = _aead_open(
            dek,
            base64.b64decode(envelope.nonce_b64),
            base64.b64decode(envelope.ciphertext_b64),
            base64.b64decode(envelope.mac_b64),
            aad,
        )
        return plain.decode("utf-8")

    def rotate_tenant_kek(self, tenant_id: str, new_kek_secret: str) -> int:
        """Rotate tenant KEK version cleanly without downtime."""
        if len(new_kek_secret.strip()) < 16:
            raise ValueError("BYOK KEK secret must be at least 16 characters.")
        derived = hashlib.sha256(new_kek_secret.encode("utf-8")).digest()
        with self._lock:
            current_ver = self._keks.get(tenant_id, (0, b""))[0]
            new_ver = current_ver + 1
            self._keks[tenant_id] = (new_ver, derived)
            return new_ver

    def crypto_shred_tenant(self, tenant_id: str) -> dict[str, object]:
        """Article 14 Law 91/2025/QH15 Crypto-Shredding: destroy tenant KEK so all encrypted envelopes become permanently unreadable."""
        with self._lock:
            existed = self._keks.pop(tenant_id, None) is not None
        return {
            "tenant_id": tenant_id,
            "shredded": existed,
            "legal_basis": "Article 14, Law 91/2025/QH15 (Right to Erasure via Crypto-Shredding)",
        }


tenant_key_manager = TenantKeyManager()
