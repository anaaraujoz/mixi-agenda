"""AES-256-GCM envelope encryption for Google OAuth tokens and PKCE code verifiers (§6)."""

from __future__ import annotations

import base64
import json
import os
from collections.abc import Mapping

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from mixi.shared.config import Settings

_ENVELOPE_VERSION = 0x01
_NONCE_LEN = 12
_KEY_LEN = 32
_WRAPPED_DEK_LEN = _KEY_LEN + 16  # AES-256-GCM tag is 16 bytes


class TokenEncryptionError(RuntimeError):
    """Raised when token encryption/decryption or key configuration fails.

    Never includes plaintext secrets, ciphertext, or key material.
    """


def _decode_key_bytes(raw_value: str) -> bytes:
    padded = raw_value.strip()
    if not padded:
        raise TokenEncryptionError("Token encryption key entry is empty.")
    missing_padding = len(padded) % 4
    if missing_padding:
        padded += "=" * (4 - missing_padding)
    try:
        key_bytes = base64.b64decode(padded.encode("ascii"), altchars=b"-_", validate=True)
    except (ValueError, UnicodeEncodeError):
        raise TokenEncryptionError("Token encryption key entry is invalid.") from None
    if len(key_bytes) != _KEY_LEN:
        raise TokenEncryptionError("Token encryption key must be 32 bytes.")
    return key_bytes


def _unique_keys(entries: list[tuple[str, object]]) -> dict[str, object]:
    keys = dict(entries)
    if len(keys) != len(entries):
        raise TokenEncryptionError("Duplicate encryption key ID.")
    return keys


def _validate_key_id(value: str) -> None:
    if not isinstance(value, str) or not value or value.strip() != value or not value.isprintable():
        raise TokenEncryptionError("Invalid encryption key ID.")
    if len(value.encode("utf-8")) > 255:
        raise TokenEncryptionError("Encryption key ID exceeds maximum length.")


class TokenEnvelopeCipher:
    """Envelope cipher wrapping a fresh 256-bit DEK per value with key-ID rotation."""

    def __init__(self, *, active_key_id: str, keys: Mapping[str, bytes]) -> None:
        _validate_key_id(active_key_id)
        if not keys:
            raise TokenEncryptionError("At least one encryption key is required.")

        validated: dict[str, bytes] = {}
        for key_id, key_bytes in keys.items():
            _validate_key_id(key_id)
            if not isinstance(key_bytes, bytes) or len(key_bytes) != _KEY_LEN:
                raise TokenEncryptionError("All encryption keys must be 32 bytes.")
            validated[key_id] = bytes(key_bytes)

        if active_key_id not in validated:
            raise TokenEncryptionError("Active encryption key ID is not present in key ring.")

        self._active_key_id = active_key_id
        self._keys = validated

    @property
    def active_key_id(self) -> str:
        return self._active_key_id

    @classmethod
    def from_settings(cls, settings: Settings) -> TokenEnvelopeCipher:
        """Build a cipher from Settings JSON key ring without logging secrets."""
        active_key_id = settings.token_encryption_active_key_id
        raw_keys = settings.token_encryption_keys
        if not active_key_id or not raw_keys:
            raise TokenEncryptionError("Token encryption configuration is missing.")
        try:
            parsed = json.loads(raw_keys, object_pairs_hook=_unique_keys)
        except (ValueError, RecursionError):
            raise TokenEncryptionError("Token encryption key ring is invalid.") from None
        if not isinstance(parsed, dict):
            raise TokenEncryptionError("Token encryption key ring must be a JSON object.")
        keys = {
            str(k): _decode_key_bytes(v)
            for k, v in parsed.items()
            if isinstance(k, str) and isinstance(v, str)
        }
        if len(keys) != len(parsed):
            raise TokenEncryptionError("Token encryption key ring entries must be strings.")
        return cls(active_key_id=active_key_id, keys=keys)

    def encrypt(
        self, plaintext: bytes, *, associated_data: bytes = b""
    ) -> tuple[bytes, str]:
        """Encrypt bytes using a fresh per-record DEK wrapped by the active KEK."""
        key_id = self._active_key_id
        key_id_bytes = key_id.encode("utf-8")
        kek = self._keys[key_id]

        dek = os.urandom(_KEY_LEN)
        dek_nonce = os.urandom(_NONCE_LEN)
        payload_nonce = os.urandom(_NONCE_LEN)

        dek_aad = b"dek:" + key_id_bytes + b":" + associated_data
        payload_aad = b"payload:" + key_id_bytes + b":" + associated_data

        wrapped_dek = AESGCM(kek).encrypt(dek_nonce, dek, dek_aad)
        payload_ct = AESGCM(dek).encrypt(payload_nonce, plaintext, payload_aad)

        blob = (
            bytes((_ENVELOPE_VERSION, len(key_id_bytes)))
            + key_id_bytes
            + dek_nonce
            + wrapped_dek
            + payload_nonce
            + payload_ct
        )
        return blob, key_id

    def decrypt(
        self, ciphertext: bytes, key_id: str, *, associated_data: bytes = b""
    ) -> bytes:
        """Decrypt an envelope blob verifying version, key ID, and GCM authentication tags."""
        kek = self._keys.get(key_id)
        if kek is None:
            raise TokenEncryptionError("Encryption key ID is unavailable.")
        if len(ciphertext) < 2:
            raise TokenEncryptionError("Encrypted token payload is truncated.")
        if ciphertext[0] != _ENVELOPE_VERSION:
            raise TokenEncryptionError("Unsupported encrypted token format.")

        key_id_len = ciphertext[1]
        header_end = 2 + key_id_len
        if len(ciphertext) < header_end + _NONCE_LEN + _WRAPPED_DEK_LEN + _NONCE_LEN + 16:
            raise TokenEncryptionError("Encrypted token payload is truncated.")

        try:
            embedded_key_id = ciphertext[2:header_end].decode("utf-8")
        except UnicodeDecodeError:
            raise TokenEncryptionError("Encrypted token metadata is invalid.") from None
        if embedded_key_id != key_id:
            raise TokenEncryptionError("Encryption key ID mismatch.")

        cursor = header_end
        dek_nonce = ciphertext[cursor : cursor + _NONCE_LEN]
        cursor += _NONCE_LEN
        wrapped_dek = ciphertext[cursor : cursor + _WRAPPED_DEK_LEN]
        cursor += _WRAPPED_DEK_LEN
        payload_nonce = ciphertext[cursor : cursor + _NONCE_LEN]
        cursor += _NONCE_LEN
        payload_ct = ciphertext[cursor:]

        key_id_bytes = key_id.encode("utf-8")
        dek_aad = b"dek:" + key_id_bytes + b":" + associated_data
        payload_aad = b"payload:" + key_id_bytes + b":" + associated_data

        try:
            dek = AESGCM(kek).decrypt(dek_nonce, wrapped_dek, dek_aad)
            return AESGCM(dek).decrypt(payload_nonce, payload_ct, payload_aad)
        except (InvalidTag, ValueError):
            raise TokenEncryptionError("Encrypted token authentication failed.") from None
