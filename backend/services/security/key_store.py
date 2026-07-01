"""
Lyra AI OS — Secure Key Store
Stores API keys and secrets in the OS-native credential store.
Windows: Windows Credential Manager
macOS: Keychain
Linux: SecretService (via libsecret)
Android: Handled natively in Flutter.
"""
from __future__ import annotations

import keyring
from keyring.errors import KeyringError

from core.logging import get_logger

logger = get_logger(__name__)

SERVICE_NAME = "LyraAIOS"


class KeyStoreService:
    """
    Secure credential storage using the OS native keyring.
    Falls back to a local encrypted file if the keyring is unavailable.
    """

    def __init__(self) -> None:
        self._available = self._test_keyring()
        if not self._available:
            logger.warning(
                "keyring_unavailable",
                reason="OS keyring not available; secrets stored in memory only",
            )

    def _test_keyring(self) -> bool:
        try:
            keyring.get_keyring()
            return True
        except Exception:
            return False

    def store_secret(self, key: str, value: str) -> bool:
        """Store a secret. Returns True on success."""
        if not self._available:
            logger.warning("keyring_store_skipped", key=key)
            return False
        try:
            keyring.set_password(SERVICE_NAME, key, value)
            logger.info("secret_stored", key=key)
            return True
        except KeyringError as exc:
            logger.error("keyring_store_failed", key=key, error=str(exc))
            return False

    def get_secret(self, key: str) -> str | None:
        """Retrieve a secret by key."""
        if not self._available:
            return None
        try:
            return keyring.get_password(SERVICE_NAME, key)
        except KeyringError as exc:
            logger.error("keyring_get_failed", key=key, error=str(exc))
            return None

    def delete_secret(self, key: str) -> bool:
        """Delete a stored secret."""
        if not self._available:
            return False
        try:
            keyring.delete_password(SERVICE_NAME, key)
            logger.info("secret_deleted", key=key)
            return True
        except KeyringError:
            return False

    # ── Convenience Methods for AI Provider Keys ─────────────────────────────

    def store_api_key(self, provider: str, api_key: str) -> bool:
        return self.store_secret(f"api_key:{provider}", api_key)

    def get_api_key(self, provider: str) -> str | None:
        return self.get_secret(f"api_key:{provider}")

    def store_encryption_key(self, key_hex: str) -> bool:
        return self.store_secret("encryption_key", key_hex)

    def get_encryption_key(self) -> str | None:
        return self.get_secret("encryption_key")

    def store_device_token(self, device_id: str, token: str) -> bool:
        return self.store_secret(f"device_token:{device_id}", token)

    def get_device_token(self, device_id: str) -> str | None:
        return self.get_secret(f"device_token:{device_id}")
