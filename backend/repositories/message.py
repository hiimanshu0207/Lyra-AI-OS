"""
Lyra AI OS — Message Repository
"""
from __future__ import annotations

from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from models.message import Message
from repositories.base import BaseRepository


class MessageRepository(BaseRepository[Message]):
    def __init__(self, session: AsyncSession) -> None:
        super().__init__(Message, session)

    async def list_by_conversation(
        self,
        conversation_id: str,
        skip: int = 0,
        limit: int = 100,
        reverse: bool = False,
    ) -> list[Message]:
        order = desc(Message.created_at) if reverse else Message.created_at
        stmt = (
            select(Message)
            .where(Message.conversation_id == conversation_id)
            .order_by(order)
            .offset(skip)
            .limit(limit)
        )
        result = await self._session.execute(stmt)
        return list(result.scalars().all())

    async def get_recent_context(
        self, conversation_id: str, limit: int = 20
    ) -> list[Message]:
        """Get the last N messages for context injection (chronological order)."""
        stmt = (
            select(Message)
            .where(Message.conversation_id == conversation_id)
            .order_by(desc(Message.created_at))
            .limit(limit)
        )
        result = await self._session.execute(stmt)
        messages = list(result.scalars().all())
        return list(reversed(messages))  # chronological

    async def count_by_conversation(self, conversation_id: str) -> int:
        return await self.count(Message.conversation_id == conversation_id)
