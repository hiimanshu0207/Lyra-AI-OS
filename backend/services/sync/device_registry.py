"""
Lyra AI OS — Device Registry
Manages device identities, pairing tokens, and trust relationships.
"""
from __future__ import annotations

import secrets

from sqlalchemy.ext.asyncio import AsyncSession

from config import get_settings
from core.logging import get_logger
from database import get_db_session
from models.sync import DeviceRecord, DeviceStatus
from repositories.sync import DeviceRepository
from services.security.auth import AuthService

logger = get_logger(__name__)


class DeviceRegistryService:
    """Manages device pairing, authentication, and registry."""

    def __init__(self, auth_service: AuthService) -> None:
        self._settings = get_settings()
        self._auth = auth_service

    async def register_device(
        self,
        device_id: str,
        device_name: str,
        device_type: str,
        platform: str,
        platform_version: str | None = None,
        app_version: str | None = None,
        public_key: str | None = None,
        firebase_fcm_token: str | None = None,
        ip_address: str | None = None,
        port: int | None = None,
    ) -> tuple[DeviceRecord, str]:
        """
        Register or update a device. Returns (device_record, auth_token).
        """
        auth_token = self._auth.generate_device_pairing_token()
        token_hash = self._auth.hash_token(auth_token)

        async with get_db_session() as session:
            repo = DeviceRepository(session)
            existing = await repo.get_by_device_id(device_id)

            if existing:
                # Update existing device
                device = await repo.update(
                    existing,
                    device_name=device_name,
                    platform=platform,
                    platform_version=platform_version,
                    app_version=app_version,
                    public_key=public_key,
                    firebase_fcm_token=firebase_fcm_token,
                    auth_token_hash=token_hash,
                    last_seen_ip=ip_address,
                    last_seen_port=port,
                    status=DeviceStatus.ONLINE,
                    is_trusted=True,
                )
            else:
                device = DeviceRecord(
                    device_id=device_id,
                    device_name=device_name,
                    device_type=device_type,
                    platform=platform,
                    platform_version=platform_version,
                    app_version=app_version,
                    public_key=public_key,
                    firebase_fcm_token=firebase_fcm_token,
                    auth_token_hash=token_hash,
                    last_seen_ip=ip_address,
                    last_seen_port=port,
                    status=DeviceStatus.ONLINE,
                    is_trusted=True,
                )
                device = await repo.create(device)

        logger.info(
            "device_registered",
            device_id=device_id,
            device_name=device_name,
            platform=platform,
        )
        return device, auth_token

    async def validate_device_token(
        self, device_id: str, token: str
    ) -> bool:
        """Validate a device auth token against the stored hash."""
        async with get_db_session() as session:
            repo = DeviceRepository(session)
            device = await repo.get_by_device_id(device_id)
            if not device or not device.is_trusted or not device.auth_token_hash:
                return False
            return self._auth.verify_token_hash(token, device.auth_token_hash)

    async def mark_device_online(
        self, device_id: str, ip: str | None = None, port: int | None = None
    ) -> None:
        async with get_db_session() as session:
            repo = DeviceRepository(session)
            device = await repo.get_by_device_id(device_id)
            if device:
                await repo.update(device, status=DeviceStatus.ONLINE)
                await repo.update_last_seen(device_id, ip, port)

    async def mark_device_offline(self, device_id: str) -> None:
        async with get_db_session() as session:
            repo = DeviceRepository(session)
            device = await repo.get_by_device_id(device_id)
            if device:
                await repo.update(device, status=DeviceStatus.OFFLINE)

    async def list_devices(self) -> list[DeviceRecord]:
        async with get_db_session() as session:
            repo = DeviceRepository(session)
            return await repo.list_trusted()

    async def get_device(self, device_id: str) -> DeviceRecord | None:
        async with get_db_session() as session:
            repo = DeviceRepository(session)
            return await repo.get_by_device_id(device_id)

    async def remove_device(self, device_id: str) -> None:
        async with get_db_session() as session:
            repo = DeviceRepository(session)
            device = await repo.get_by_device_id(device_id)
            if device:
                await repo.delete(device)
        logger.info("device_removed", device_id=device_id)
