"""
Lyra AI OS — JWT Authentication Service
Device-based authentication using ECDH key exchange and JWT tokens.
"""
from __future__ import annotations

import hashlib
import hmac
import os
import secrets
from datetime import datetime, timedelta, timezone

from jose import JWTError, jwt
from passlib.context import CryptContext

from config import get_settings
from core.exceptions import AuthenticationError
from core.logging import get_logger

logger = get_logger(__name__)

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


class AuthService:
    """JWT-based authentication for device-to-device and API authentication."""

    def __init__(self) -> None:
        self._settings = get_settings()

    def create_device_token(
        self,
        device_id: str,
        device_name: str,
        device_type: str = "unknown",
    ) -> str:
        """Create a JWT access token for a device."""
        now = datetime.now(timezone.utc)
        expire = now + timedelta(
            minutes=self._settings.jwt_access_token_expire_minutes
        )
        payload = {
            "sub": device_id,
            "device_name": device_name,
            "device_type": device_type,
            "iat": now,
            "exp": expire,
            "type": "device_access",
        }
        token = jwt.encode(
            payload,
            self._settings.secret_key,
            algorithm=self._settings.jwt_algorithm,
        )
        logger.info("device_token_created", device_id=device_id)
        return token

    def verify_device_token(self, token: str) -> dict:
        """Verify a device JWT and return its payload."""
        try:
            payload = jwt.decode(
                token,
                self._settings.secret_key,
                algorithms=[self._settings.jwt_algorithm],
            )
            if payload.get("type") != "device_access":
                raise AuthenticationError("Invalid token type")
            return payload
        except JWTError as exc:
            raise AuthenticationError(f"Invalid or expired token: {exc}") from exc

    def generate_device_pairing_token(self) -> str:
        """Generate a short-lived random token for device pairing."""
        return secrets.token_hex(32)

    def hash_token(self, token: str) -> str:
        """One-way hash of a token for DB storage (using SHA-256)."""
        return hashlib.sha256(token.encode()).hexdigest()

    def verify_token_hash(self, token: str, token_hash: str) -> bool:
        """Constant-time comparison of token against stored hash."""
        expected = hashlib.sha256(token.encode()).hexdigest()
        return hmac.compare_digest(expected, token_hash)

    def hash_password(self, password: str) -> str:
        return pwd_context.hash(password)

    def verify_password(self, plain: str, hashed: str) -> bool:
        return pwd_context.verify(plain, hashed)
