"""
Lyra AI OS — Conversation Repository
"""
from __future__ import annotations

from sqlalchemy import desc, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from models.conversation import Conversation
from repositories.base import BaseRepository


class ConversationRepository(BaseRepository[Conversation]):
    def __init__(self, session: AsyncSession) -> None:
        super().__init__(Conversation, session)

    async def get_with_messages(self, conversation_id: str) -> Conversation | None:
        """Load conversation with all messages eagerly."""
        stmt = (
            select(Conversation)
            .options(selectinload(Conversation.messages))
            .where(Conversation.id == conversation_id)
        )
        result = await self._session.execute(stmt)
        return result.scalar_one_or_none()

    async def list_active(
        self,
        skip: int = 0,
        limit: int = 50,
        include_archived: bool = False,
    ) -> list[Conversation]:
        """List conversations, pinned first, then by updated_at desc."""
        stmt = select(Conversation)
        if not include_archived:
            stmt = stmt.where(Conversation.is_archived == False)  # noqa: E712
        stmt = stmt.order_by(
            Conversation.is_pinned.desc(),
            desc(Conversation.updated_at),
        ).offset(skip).limit(limit)
        result = await self._session.execute(stmt)
        return list(result.scalars().all())

    async def increment_message_count(
        self, conversation_id: str, token_delta: int = 0
    ) -> None:
        """Atomically increment message and token counts."""
        stmt = (
            update(Conversation)
            .where(Conversation.id == conversation_id)
            .values(
                message_count=Conversation.message_count + 1,
                token_count=Conversation.token_count + token_delta,
            )
        )
        await self._session.execute(stmt)

    async def search_by_title(
        self, query: str, skip: int = 0, limit: int = 20
    ) -> list[Conversation]:
        stmt = (
            select(Conversation)
            .where(Conversation.title.ilike(f"%{query}%"))
            .order_by(desc(Conversation.updated_at))
            .offset(skip)
            .limit(limit)
        )
        result = await self._session.execute(stmt)
        return list(result.scalars().all())
