"""
Lyra AI OS — Security Service Tests
Tests EncryptionService, AuthService, and basic security operations.
"""
from __future__ import annotations

import pytest

from services.security.encryption import EncryptionService
from services.security.auth import AuthService


class TestEncryptionService:
    """Tests for AES-256-GCM encryption."""

    def setup_method(self):
        key = EncryptionService.generate_key()
        self.enc = EncryptionService(key)

    def test_encrypt_decrypt_roundtrip(self):
        plaintext = "Hello, Lyra!"
        ciphertext = self.enc.encrypt(plaintext)
        assert ciphertext != plaintext
        result = self.enc.decrypt(ciphertext)
        assert result == plaintext

    def test_encrypt_empty_string(self):
        ciphertext = self.enc.encrypt("")
        assert self.enc.decrypt(ciphertext) == ""

    def test_encrypt_unicode(self):
        text = "こんにちは Lyra 🚀"
        assert self.enc.decrypt(self.enc.encrypt(text)) == text

    def test_generate_key_length(self):
        key = EncryptionService.generate_key()
        # hex-encoded 32 bytes = 64 chars
        assert len(key) == 64

    def test_unique_ciphertext_per_call(self):
        """Each call generates a unique ciphertext (random nonce)."""
        c1 = self.enc.encrypt("same")
        c2 = self.enc.encrypt("same")
        assert c1 != c2

    def test_decrypt_wrong_key_raises(self):
        from core.exceptions import DecryptionError
        other_key = EncryptionService.generate_key()
        other_enc = EncryptionService(other_key)
        ciphertext = self.enc.encrypt("secret")
        with pytest.raises(DecryptionError):
            other_enc.decrypt(ciphertext)

    def test_encrypt_decrypt_bytes(self):
        data = b"binary data \x00\xff\xab"
        encrypted = self.enc.encrypt_bytes(data)
        decrypted = self.enc.decrypt_bytes(encrypted)
        assert decrypted == data

    def test_with_associated_data(self):
        aad = b"device:abc123"
        ciphertext = self.enc.encrypt("payload", associated_data=aad)
        # Correct AAD decrypts fine
        assert self.enc.decrypt(ciphertext, associated_data=aad) == "payload"
        # Wrong AAD raises
        from core.exceptions import DecryptionError
        with pytest.raises(DecryptionError):
            self.enc.decrypt(ciphertext, associated_data=b"wrong")


class TestAuthService:
    """Tests for JWT auth and token operations."""

    def setup_method(self):
        self.auth = AuthService()

    def test_create_and_verify_device_token(self):
        device_id = "device-xyz"
        device_name = "My Test Device"
        token = self.auth.create_device_token(device_id, device_name)
        assert isinstance(token, str)
        payload = self.auth.verify_device_token(token)
        assert payload is not None
        assert payload.get("sub") == device_id
        assert payload.get("device_name") == device_name

    def test_invalid_token_raises_auth_error(self):
        from core.exceptions import AuthenticationError
        with pytest.raises(AuthenticationError):
            self.auth.verify_device_token("not.a.valid.token")

    def test_generate_pairing_token_length(self):
        token = self.auth.generate_device_pairing_token()
        assert len(token) >= 32

    def test_hash_and_verify_token(self):
        token = self.auth.generate_device_pairing_token()
        hashed = self.auth.hash_token(token)
        assert self.auth.verify_token_hash(token, hashed)
        assert not self.auth.verify_token_hash("wrong", hashed)
