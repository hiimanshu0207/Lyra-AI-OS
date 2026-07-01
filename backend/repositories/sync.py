"""
Lyra AI OS — Sync Repository
"""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from models.sync import DeviceRecord, SyncQueueItem, SyncStatus
from repositories.base import BaseRepository


class SyncRepository(BaseRepository[SyncQueueItem]):
    def __init__(self, session: AsyncSession) -> None:
        super().__init__(SyncQueueItem, session)

    async def get_pending(self, limit: int = 50) -> list[SyncQueueItem]:
        """Get pending items ordered by lamport clock."""
        stmt = (
            select(SyncQueueItem)
            .where(SyncQueueItem.status == SyncStatus.PENDING)
            .order_by(SyncQueueItem.lamport_clock)
            .limit(limit)
        )
        result = await self._session.execute(stmt)
        return list(result.scalars().all())

    async def get_since_lamport(
        self, since_clock: int, device_id: str | None = None
    ) -> list[SyncQueueItem]:
        stmt = select(SyncQueueItem).where(
            SyncQueueItem.lamport_clock > since_clock,
            SyncQueueItem.status == SyncStatus.SYNCED,
        )
        if device_id:
            # Exclude items from the requesting device
            stmt = stmt.where(SyncQueueItem.source_device_id != device_id)
        result = await self._session.execute(stmt)
        return list(result.scalars().all())

    async def mark_synced(self, item_id: str) -> None:
        stmt = (
            update(SyncQueueItem)
            .where(SyncQueueItem.id == item_id)
            .values(status=SyncStatus.SYNCED, synced_at=datetime.now(timezone.utc))
        )
        await self._session.execute(stmt)

    async def mark_failed(self, item_id: str, error: str) -> None:
        stmt = (
            update(SyncQueueItem)
            .where(SyncQueueItem.id == item_id)
            .values(
                status=SyncStatus.FAILED,
                retry_count=SyncQueueItem.retry_count + 1,
                error_message=error,
            )
        )
        await self._session.execute(stmt)

    async def count_pending(self) -> int:
        return await self.count(SyncQueueItem.status == SyncStatus.PENDING)


class DeviceRepository(BaseRepository[DeviceRecord]):
    def __init__(self, session: AsyncSession) -> None:
        super().__init__(DeviceRecord, session)

    async def get_by_device_id(self, device_id: str) -> DeviceRecord | None:
        stmt = select(DeviceRecord).where(DeviceRecord.device_id == device_id)
        result = await self._session.execute(stmt)
        return result.scalar_one_or_none()

    async def list_trusted(self) -> list[DeviceRecord]:
        stmt = select(DeviceRecord).where(DeviceRecord.is_trusted == True)  # noqa: E712
        result = await self._session.execute(stmt)
        return list(result.scalars().all())

    async def update_last_seen(
        self, device_id: str, ip: str | None = None, port: int | None = None
    ) -> None:
        values: dict = {"last_seen_at": datetime.now(timezone.utc)}
        if ip:
            values["last_seen_ip"] = ip
        if port:
            values["last_seen_port"] = port
        stmt = (
            update(DeviceRecord)
            .where(DeviceRecord.device_id == device_id)
            .values(**values)
        )
        await self._session.execute(stmt)
