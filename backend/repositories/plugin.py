"""
Lyra AI OS — Plugin Repository
"""
from __future__ import annotations

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from models.plugin import PluginRecord
from repositories.base import BaseRepository


class PluginRepository(BaseRepository[PluginRecord]):
    def __init__(self, session: AsyncSession) -> None:
        super().__init__(PluginRecord, session)

    async def get_by_plugin_id(self, plugin_id: str) -> PluginRecord | None:
        stmt = select(PluginRecord).where(PluginRecord.plugin_id == plugin_id)
        result = await self._session.execute(stmt)
        return result.scalar_one_or_none()

    async def list_enabled(self) -> list[PluginRecord]:
        stmt = select(PluginRecord).where(PluginRecord.is_enabled == True)  # noqa: E712
        result = await self._session.execute(stmt)
        return list(result.scalars().all())

    async def set_loaded(self, plugin_id: str, loaded: bool, error: str | None = None) -> None:
        stmt = (
            update(PluginRecord)
            .where(PluginRecord.plugin_id == plugin_id)
            .values(is_loaded=loaded, load_error=error)
        )
        await self._session.execute(stmt)

    async def update_settings(self, plugin_id: str, settings_json: str) -> None:
        stmt = (
            update(PluginRecord)
            .where(PluginRecord.plugin_id == plugin_id)
            .values(settings_json=settings_json)
        )
        await self._session.execute(stmt)
