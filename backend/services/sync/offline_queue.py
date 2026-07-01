"""
Lyra AI OS — Offline Sync Queue
Persists sync items to SQLite when devices are unreachable.
Automatically drains the queue when connectivity is restored.
"""
from __future__ import annotations

import asyncio
import json
from datetime import datetime, timezone
from typing import Any

from core.logging import get_logger
from database import get_db_session
from models.sync import SyncQueueItem, SyncStatus
from repositories.sync import SyncRepository

logger = get_logger(__name__)

DRAIN_INTERVAL = 10  # seconds between drain attempts
MAX_RETRIES = 5


class OfflineQueue:
    """
    Persistent queue for sync items that couldn't be delivered.
    Items survive application restarts.
    """

    def __init__(self) -> None:
        self._drain_task: asyncio.Task | None = None
        self._delivery_fn: Any = None  # Callable set by HybridSyncRouter

    def set_delivery_function(self, fn: Any) -> None:
        """Register the function to call when draining the queue."""
        self._delivery_fn = fn

    async def start(self) -> None:
        """Start the background drain loop."""
        self._drain_task = asyncio.create_task(
            self._drain_loop(), name="offline_queue_drain"
        )
        logger.info("offline_queue_started")

    async def stop(self) -> None:
        if self._drain_task:
            self._drain_task.cancel()
            try:
                await self._drain_task
            except asyncio.CancelledError:
                pass

    async def enqueue(
        self,
        item_type: str,
        operation: str,
        payload_encrypted: str,
        target_device_ids: list[str],
        source_device_id: str,
        lamport_clock: int = 0,
    ) -> SyncQueueItem:
        """Add an item to the offline queue."""
        item = SyncQueueItem(
            item_type=item_type,
            operation=operation,
            payload_encrypted=payload_encrypted,
            target_device_ids=json.dumps(target_device_ids),
            source_device_id=source_device_id,
            status=SyncStatus.PENDING,
            lamport_clock=lamport_clock,
        )
        async with get_db_session() as session:
            repo = SyncRepository(session)
            item = await repo.create(item)

        logger.debug(
            "sync_item_queued",
            item_id=item.id,
            item_type=item_type,
            operation=operation,
        )
        return item

    async def _drain_loop(self) -> None:
        """Periodically attempt to deliver queued items."""
        while True:
            await asyncio.sleep(DRAIN_INTERVAL)
            if self._delivery_fn:
                await self._drain()

    async def _drain(self) -> None:
        """Try to deliver all pending items."""
        async with get_db_session() as session:
            repo = SyncRepository(session)
            pending = await repo.get_pending(limit=50)

        if not pending:
            return

        logger.info("offline_queue_draining", count=len(pending))

        for item in pending:
            if item.retry_count >= MAX_RETRIES:
                async with get_db_session() as session:
                    repo = SyncRepository(session)
                    await repo.mark_failed(item.id, "Max retries exceeded")
                continue

            try:
                await self._delivery_fn(item)
                async with get_db_session() as session:
                    repo = SyncRepository(session)
                    await repo.mark_synced(item.id)
            except Exception as exc:
                async with get_db_session() as session:
                    repo = SyncRepository(session)
                    await repo.mark_failed(item.id, str(exc))
                logger.warning(
                    "queue_item_delivery_failed",
                    item_id=item.id,
                    retry=item.retry_count + 1,
                    error=str(exc),
                )

    async def count_pending(self) -> int:
        async with get_db_session() as session:
            repo = SyncRepository(session)
            return await repo.count_pending()
