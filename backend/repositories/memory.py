"""
Lyra AI OS — Memory Repository
"""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import desc, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from models.memory import MemoryItem
from repositories.base import BaseRepository


class MemoryRepository(BaseRepository[MemoryItem]):
    def __init__(self, session: AsyncSession) -> None:
        super().__init__(MemoryItem, session)

    async def list_by_type(
        self,
        memory_type: str,
        skip: int = 0,
        limit: int = 50,
        include_deleted: bool = False,
    ) -> list[MemoryItem]:
        stmt = select(MemoryItem).where(MemoryItem.memory_type == memory_type)
        if not include_deleted:
            stmt = stmt.where(MemoryItem.is_deleted == False)  # noqa: E712
        stmt = stmt.order_by(desc(MemoryItem.importance_score)).offset(skip).limit(limit)
        result = await self._session.execute(stmt)
        return list(result.scalars().all())

    async def list_all_with_embeddings(self) -> list[MemoryItem]:
        """Load all non-deleted items that have embeddings for similarity search."""
        stmt = (
            select(MemoryItem)
            .where(MemoryItem.is_deleted == False)  # noqa: E712
            .where(MemoryItem.embedding.isnot(None))
        )
        result = await self._session.execute(stmt)
        return list(result.scalars().all())

    async def get_clipboard_history(
        self, skip: int = 0, limit: int = 50
    ) -> list[MemoryItem]:
        stmt = (
            select(MemoryItem)
            .where(MemoryItem.memory_type == "clipboard_item")
            .where(MemoryItem.is_deleted == False)  # noqa: E712
            .order_by(desc(MemoryItem.created_at))
            .offset(skip)
            .limit(limit)
        )
        result = await self._session.execute(stmt)
        return list(result.scalars().all())

    async def get_pinned(self) -> list[MemoryItem]:
        stmt = (
            select(MemoryItem)
            .where(MemoryItem.is_pinned == True)  # noqa: E712
            .where(MemoryItem.is_deleted == False)  # noqa: E712
            .order_by(desc(MemoryItem.importance_score))
        )
        result = await self._session.execute(stmt)
        return list(result.scalars().all())

    async def soft_delete(self, item_id: str) -> None:
        stmt = (
            update(MemoryItem)
            .where(MemoryItem.id == item_id)
            .values(is_deleted=True)
        )
        await self._session.execute(stmt)

    async def increment_access(self, item_id: str) -> None:
        stmt = (
            update(MemoryItem)
            .where(MemoryItem.id == item_id)
            .values(
                access_count=MemoryItem.access_count + 1,
                last_accessed_at=datetime.now(timezone.utc),
            )
        )
        await self._session.execute(stmt)

    async def prune_expired(self) -> int:
        """Soft-delete all expired memory items. Returns count pruned."""
        now = datetime.now(timezone.utc)
        stmt = (
            update(MemoryItem)
            .where(MemoryItem.expires_at <= now)
            .where(MemoryItem.is_deleted == False)  # noqa: E712
            .values(is_deleted=True)
        )
        result = await self._session.execute(stmt)
        return result.rowcount
