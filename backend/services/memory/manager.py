"""
Lyra AI OS — Memory Manager
Manages all long-term AI memory: semantic search, context injection,
automatic memory extraction from conversations, importance scoring, and pruning.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from config import get_settings
from core.events import MemoryItemAddedEvent, get_event_bus
from core.logging import get_logger
from models.memory import MemoryItem, MemoryType
from repositories.memory import MemoryRepository
from services.memory.embeddings import EmbeddingService

logger = get_logger(__name__)


class MemoryManager:
    """
    Central memory management service.
    All memory operations go through this class.
    """

    def __init__(self, embedding_service: EmbeddingService) -> None:
        self._settings = get_settings()
        self._embedding_service = embedding_service
        self._event_bus = get_event_bus()

    async def initialize(self, session: AsyncSession) -> None:
        """
        Called on startup. Rebuilds the FAISS index from the database.
        """
        repo = MemoryRepository(session)
        items_with_embeddings = await repo.list_all_with_embeddings()
        pairs = [
            (item.id, item.embedding)
            for item in items_with_embeddings
            if item.embedding
        ]
        self._embedding_service.rebuild_index(pairs)
        logger.info(
            "memory_initialized",
            index_size=self._embedding_service.index_size,
        )

    async def add_memory(
        self,
        session: AsyncSession,
        memory_type: str,
        content: str,
        summary: str | None = None,
        importance_score: float = 0.5,
        tags: list[str] | None = None,
        metadata: dict[str, Any] | None = None,
        source_conversation_id: str | None = None,
        source_device_id: str | None = None,
        is_pinned: bool = False,
    ) -> MemoryItem:
        """Add a new memory item with semantic embedding."""
        repo = MemoryRepository(session)

        # Generate embedding
        embedding_vector = self._embedding_service.embed(content)
        embedding_bytes = self._embedding_service.serialize(embedding_vector)

        item = MemoryItem(
            memory_type=memory_type,
            content=content,
            summary=summary or content[:200],
            embedding=embedding_bytes,
            importance_score=importance_score,
            tags=json.dumps(tags or []),
            metadata_json=json.dumps(metadata or {}),
            source_conversation_id=source_conversation_id,
            source_device_id=source_device_id,
            is_pinned=is_pinned,
        )

        item = await repo.create(item)

        # Add to live FAISS index
        self._embedding_service.add_to_index(item.id, embedding_vector)

        # Publish event
        await self._event_bus.publish(MemoryItemAddedEvent(
            memory_id=item.id,
            memory_type=memory_type,
            content=content[:200],
        ))

        logger.info(
            "memory_item_added",
            id=item.id,
            type=memory_type,
            importance=importance_score,
        )
        return item

    async def search_memory(
        self,
        session: AsyncSession,
        query: str,
        memory_types: list[str] | None = None,
        limit: int = 10,
        min_score: float = 0.5,
    ) -> list[tuple[MemoryItem, float]]:
        """
        Semantic search over all memory items.
        Returns list of (MemoryItem, similarity_score) tuples sorted by score.
        """
        repo = MemoryRepository(session)
        query_embedding = self._embedding_service.embed(query)
        matches = self._embedding_service.search(
            query_embedding, top_k=limit * 3, min_score=min_score
        )

        if not matches:
            return []

        # Fetch matched items from DB
        results: list[tuple[MemoryItem, float]] = []
        for item_id, score in matches:
            if item_id == "__deleted__":
                continue
            item = await repo.get_by_id(item_id)
            if item and not item.is_deleted:
                if memory_types and item.memory_type not in memory_types:
                    continue
                await repo.increment_access(item_id)
                results.append((item, score))
            if len(results) >= limit:
                break

        return results

    async def get_context_for_prompt(
        self,
        session: AsyncSession,
        query: str,
        conversation_id: str | None = None,
    ) -> str:
        """
        Build a memory context block to prepend to AI prompts.
        Retrieves the most relevant memories for the query.
        Returns formatted string for injection into system prompt.
        """
        if not self._settings.memory_enabled:
            return ""

        results = await self.search_memory(
            session,
            query,
            limit=self._settings.memory_max_context_items,
            min_score=self._settings.memory_similarity_threshold,
        )

        if not results:
            return ""

        lines = ["[Lyra Memory Context — use this to personalize your response]"]
        for item, score in results:
            lines.append(f"- [{item.memory_type}] {item.summary or item.content[:150]}")

        context = "\n".join(lines)
        logger.debug(
            "memory_context_built",
            item_count=len(results),
            conversation_id=conversation_id,
        )
        return context

    async def extract_memories_from_conversation(
        self,
        session: AsyncSession,
        conversation_id: str,
        user_message: str,
        assistant_response: str,
    ) -> list[MemoryItem]:
        """
        Automatically extract memory-worthy facts from a conversation turn.
        Uses simple heuristics — in production could use an AI extraction call.
        """
        extracted: list[MemoryItem] = []

        # Heuristic: detect user preferences
        preference_triggers = [
            "i prefer", "i like", "i love", "i hate", "i don't like",
            "call me", "my name is", "i am ", "i'm ", "remember that",
            "always ", "never ", "i usually",
        ]
        lower_msg = user_message.lower()
        for trigger in preference_triggers:
            if trigger in lower_msg:
                # Extract the sentence containing the trigger
                for sentence in user_message.split("."):
                    if trigger in sentence.lower() and len(sentence.strip()) > 10:
                        item = await self.add_memory(
                            session,
                            memory_type=MemoryType.USER_PREFERENCE,
                            content=sentence.strip(),
                            importance_score=0.8,
                            source_conversation_id=conversation_id,
                            tags=["auto_extracted", "preference"],
                        )
                        extracted.append(item)
                        break
                break

        return extracted

    async def add_clipboard_item(
        self,
        session: AsyncSession,
        content: str,
        content_type: str = "text",
        device_id: str | None = None,
    ) -> MemoryItem:
        """Add an item to clipboard history."""
        repo = MemoryRepository(session)
        # Enforce clipboard history limit
        existing = await repo.get_clipboard_history(limit=self._settings.clipboard_history_limit)
        if len(existing) >= self._settings.clipboard_history_limit:
            # Soft-delete the oldest
            await repo.soft_delete(existing[-1].id)

        return await self.add_memory(
            session,
            memory_type=MemoryType.CLIPBOARD_ITEM,
            content=content,
            summary=content[:100],
            importance_score=0.3,
            tags=["clipboard", content_type],
            source_device_id=device_id,
            metadata={"content_type": content_type},
        )

    async def delete_memory(
        self, session: AsyncSession, memory_id: str
    ) -> None:
        """Soft-delete a memory item."""
        repo = MemoryRepository(session)
        await repo.soft_delete(memory_id)
        self._embedding_service.remove_from_index(memory_id)

    async def update_memory(
        self,
        session: AsyncSession,
        memory_id: str,
        content: str | None = None,
        importance_score: float | None = None,
        is_pinned: bool | None = None,
        tags: list[str] | None = None,
    ) -> MemoryItem | None:
        """Update a memory item, re-embedding if content changed."""
        repo = MemoryRepository(session)
        item = await repo.get_by_id(memory_id)
        if not item:
            return None

        kwargs: dict[str, Any] = {}
        if content is not None:
            embedding_vector = self._embedding_service.embed(content)
            kwargs["content"] = content
            kwargs["embedding"] = self._embedding_service.serialize(embedding_vector)
            # Update FAISS index
            self._embedding_service.remove_from_index(memory_id)
            self._embedding_service.add_to_index(memory_id, embedding_vector)

        if importance_score is not None:
            kwargs["importance_score"] = importance_score
        if is_pinned is not None:
            kwargs["is_pinned"] = is_pinned
        if tags is not None:
            kwargs["tags"] = json.dumps(tags)

        return await repo.update(item, **kwargs)

    async def prune_expired(self, session: AsyncSession) -> int:
        """Remove expired memory items."""
        repo = MemoryRepository(session)
        count = await repo.prune_expired()
        if count > 0:
            logger.info("memory_pruned", count=count)
        return count

    def deserialize_tags(self, item: MemoryItem) -> list[str]:
        """Helper to deserialize tags JSON from model."""
        try:
            return json.loads(item.tags or "[]")
        except (json.JSONDecodeError, TypeError):
            return []

    def deserialize_metadata(self, item: MemoryItem) -> dict[str, Any]:
        """Helper to deserialize metadata JSON from model."""
        try:
            return json.loads(item.metadata_json or "{}")
        except (json.JSONDecodeError, TypeError):
            return {}
