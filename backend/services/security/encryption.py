"""
Lyra AI OS — AES-256-GCM Encryption Service
All data encrypted before leaving the device. Used for sync payloads and local storage.
"""
from __future__ import annotations

import base64
import os
import struct

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from core.exceptions import DecryptionError
from core.logging import get_logger

logger = get_logger(__name__)

# Nonce size for AES-GCM: 12 bytes (96 bits) — NIST recommended
NONCE_SIZE = 12
# Tag size: 16 bytes (128 bits)
TAG_SIZE = 16


class EncryptionService:
    """
    AES-256-GCM authenticated encryption.
    Each encryption generates a fresh random nonce, prepended to the ciphertext.
    Format: [nonce (12 bytes)] + [ciphertext + auth_tag]
    """

    def __init__(self, key_hex: str) -> None:
        """
        Initialize with a 32-byte (256-bit) hex-encoded key.
        The key should come from the OS keystore (never hardcoded).
        """
        key_bytes = bytes.fromhex(key_hex)
        if len(key_bytes) != 32:
            raise ValueError("Encryption key must be exactly 32 bytes (256 bits)")
        self._aesgcm = AESGCM(key_bytes)
        self._key_bytes = key_bytes

    def encrypt(self, plaintext: str | bytes, associated_data: bytes | None = None) -> str:
        """
        Encrypt plaintext and return base64-encoded ciphertext with prepended nonce.
        associated_data is authenticated but not encrypted (AAD).
        """
        if isinstance(plaintext, str):
            plaintext = plaintext.encode("utf-8")

        nonce = os.urandom(NONCE_SIZE)
        ciphertext = self._aesgcm.encrypt(nonce, plaintext, associated_data)
        combined = nonce + ciphertext
        return base64.b64encode(combined).decode("ascii")

    def decrypt(self, ciphertext_b64: str, associated_data: bytes | None = None) -> str:
        """
        Decrypt a base64-encoded ciphertext. Returns plaintext as string.
        Raises DecryptionError on any failure (wrong key, tampered data, etc.).
        """
        try:
            combined = base64.b64decode(ciphertext_b64)
            if len(combined) < NONCE_SIZE + TAG_SIZE:
                raise DecryptionError()

            nonce = combined[:NONCE_SIZE]
            ciphertext = combined[NONCE_SIZE:]
            plaintext = self._aesgcm.decrypt(nonce, ciphertext, associated_data)
            return plaintext.decode("utf-8")
        except InvalidTag:
            logger.warning("decryption_failed_invalid_tag")
            raise DecryptionError()
        except Exception as exc:
            logger.warning("decryption_failed", error=str(exc))
            raise DecryptionError() from exc

    def encrypt_bytes(self, data: bytes, associated_data: bytes | None = None) -> bytes:
        """Encrypt raw bytes, returns raw bytes (nonce + ciphertext)."""
        nonce = os.urandom(NONCE_SIZE)
        ciphertext = self._aesgcm.encrypt(nonce, data, associated_data)
        return nonce + ciphertext

    def decrypt_bytes(self, data: bytes, associated_data: bytes | None = None) -> bytes:
        """Decrypt raw bytes."""
        try:
            if len(data) < NONCE_SIZE + TAG_SIZE:
                raise DecryptionError()
            nonce = data[:NONCE_SIZE]
            ciphertext = data[NONCE_SIZE:]
            return self._aesgcm.decrypt(nonce, ciphertext, associated_data)
        except InvalidTag:
            raise DecryptionError()
        except Exception as exc:
            raise DecryptionError() from exc

    @staticmethod
    def generate_key() -> str:
        """Generate a new random 256-bit key, returned as hex string."""
        return os.urandom(32).hex()

    @staticmethod
    def derive_device_aad(device_id: str) -> bytes:
        """Create associated data from a device ID for binding."""
        return f"lyra:device:{device_id}".encode("utf-8")
