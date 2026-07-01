"""
Lyra AI OS — CRDT Conflict Resolver
Handles sync conflicts for clipboard, memory, and file metadata.
Uses Last-Write-Wins with Lamport clock ordering as the default strategy.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from enum import Enum
from typing import Any

from core.logging import get_logger

logger = get_logger(__name__)


class ConflictStrategy(str, Enum):
    LAST_WRITE_WINS = "last_write_wins"
    MERGE = "merge"
    ASK_USER = "ask_user"


@dataclass
class SyncPayload:
    """Decrypted sync item payload."""
    item_id: str
    item_type: str
    operation: str
    data: dict[str, Any]
    lamport_clock: int
    device_id: str
    timestamp: float  # Unix timestamp


@dataclass
class ConflictResolution:
    resolved: bool
    winner: SyncPayload | None
    needs_user_input: bool = False
    merge_result: dict[str, Any] | None = None


class ConflictResolver:
    """
    CRDT-inspired conflict resolution for Lyra sync.
    Each item type can have a different resolution strategy.
    """

    # Per item-type strategy overrides
    TYPE_STRATEGIES: dict[str, ConflictStrategy] = {
        "clipboard_item": ConflictStrategy.LAST_WRITE_WINS,
        "memory": ConflictStrategy.LAST_WRITE_WINS,
        "conversation": ConflictStrategy.MERGE,
        "file_meta": ConflictStrategy.LAST_WRITE_WINS,
        "preference": ConflictStrategy.LAST_WRITE_WINS,
    }

    def __init__(self, default_strategy: ConflictStrategy = ConflictStrategy.LAST_WRITE_WINS) -> None:
        self._default_strategy = default_strategy

    def resolve(
        self,
        local: SyncPayload,
        remote: SyncPayload,
    ) -> ConflictResolution:
        """
        Resolve a conflict between local and remote versions of an item.
        Returns a ConflictResolution indicating the winner or merge result.
        """
        strategy = self.TYPE_STRATEGIES.get(local.item_type, self._default_strategy)
        logger.debug(
            "conflict_resolving",
            item_id=local.item_id,
            item_type=local.item_type,
            strategy=strategy,
            local_clock=local.lamport_clock,
            remote_clock=remote.lamport_clock,
        )

        if strategy == ConflictStrategy.LAST_WRITE_WINS:
            return self._last_write_wins(local, remote)
        elif strategy == ConflictStrategy.MERGE:
            return self._merge(local, remote)
        else:
            # ASK_USER
            return ConflictResolution(
                resolved=False,
                winner=None,
                needs_user_input=True,
            )

    def _last_write_wins(
        self, local: SyncPayload, remote: SyncPayload
    ) -> ConflictResolution:
        """Higher Lamport clock wins. Tie-break by device_id (lexicographic)."""
        if local.lamport_clock > remote.lamport_clock:
            winner = local
        elif remote.lamport_clock > local.lamport_clock:
            winner = remote
        else:
            # Same clock — deterministic tie-break
            winner = local if local.device_id > remote.device_id else remote

        logger.debug(
            "conflict_resolved_lww",
            winner_device=winner.device_id,
            clock=winner.lamport_clock,
        )
        return ConflictResolution(resolved=True, winner=winner)

    def _merge(
        self, local: SyncPayload, remote: SyncPayload
    ) -> ConflictResolution:
        """
        Field-level merge: for dict payloads, newer field values win.
        For list fields, union with deduplication.
        """
        merged = dict(local.data)

        for key, remote_value in remote.data.items():
            local_value = local.data.get(key)

            if local_value is None:
                merged[key] = remote_value
            elif isinstance(local_value, list) and isinstance(remote_value, list):
                # Union merge
                seen = set()
                union = []
                for item in local_value + remote_value:
                    item_key = json.dumps(item, sort_keys=True)
                    if item_key not in seen:
                        seen.add(item_key)
                        union.append(item)
                merged[key] = union
            else:
                # For scalar fields: remote wins if remote has higher clock
                if remote.lamport_clock >= local.lamport_clock:
                    merged[key] = remote_value

        logger.debug("conflict_resolved_merge", item_id=local.item_id)
        return ConflictResolution(
            resolved=True,
            winner=None,
            merge_result=merged,
        )

    def increment_lamport(self, current: int, incoming: int) -> int:
        """Update Lamport clock: max(current, incoming) + 1."""
        return max(current, incoming) + 1
