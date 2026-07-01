"""
Lyra AI OS — Hybrid Sync Router
Selects the best transport (LAN → Firebase) and manages delivery with offline queuing.
"""
from __future__ import annotations

import json
from typing import Any, Literal

import httpx

from config import get_settings
from core.logging import get_logger
from services.security.encryption import EncryptionService
from services.sync.conflict_resolver import ConflictResolver
from services.sync.lan_discovery import LANDiscovery, LANPeer
from services.sync.offline_queue import OfflineQueue

logger = get_logger(__name__)

Transport = Literal["lan", "firebase", "none"]


class HybridSyncRouter:
    """
    Routes sync payloads over the best available transport:
    1. LAN (direct HTTP, lowest latency)
    2. Firebase (cloud relay for cross-network)
    3. Offline queue (persisted to SQLite for retry)
    """

    def __init__(
        self,
        encryption_service: EncryptionService,
        lan_discovery: LANDiscovery,
        offline_queue: OfflineQueue,
        conflict_resolver: ConflictResolver,
        firebase_sync: Any | None = None,
    ) -> None:
        self._settings = get_settings()
        self._encryption = encryption_service
        self._lan = lan_discovery
        self._offline_queue = offline_queue
        self._conflict_resolver = conflict_resolver
        self._firebase = firebase_sync
        self._lamport_clock = 0

        # Register delivery function with offline queue
        self._offline_queue.set_delivery_function(self._deliver_queue_item)

    async def start(self) -> None:
        await self._lan.start()
        await self._offline_queue.start()
        logger.info("hybrid_sync_router_started")

    async def stop(self) -> None:
        await self._lan.stop()
        await self._offline_queue.stop()

    def _tick_clock(self, incoming: int = 0) -> int:
        """Advance Lamport clock."""
        self._lamport_clock = max(self._lamport_clock, incoming) + 1
        return self._lamport_clock

    async def push(
        self,
        item_type: str,
        operation: str,
        payload: dict[str, Any],
        target_device_ids: list[str] | None = None,
        source_device_id: str | None = None,
    ) -> Transport:
        """
        Encrypt and push a sync item to all target devices.
        Returns the transport actually used.
        """
        source_id = source_device_id or self._settings.device_id
        clock = self._tick_clock()

        # Encrypt payload before transmission
        encrypted = self._encryption.encrypt(json.dumps(payload))

        # Resolve targets
        if target_device_ids is None:
            # Broadcast to all known peers
            target_device_ids = [p.device_id for p in self._lan.get_peers()]

        transport_used: Transport = "none"

        for device_id in target_device_ids:
            # Try LAN first
            peer = self._lan.get_peer(device_id)
            if peer:
                success = await self._send_via_lan(peer, item_type, operation, encrypted, clock, source_id)
                if success:
                    transport_used = "lan"
                    continue

            # Try Firebase
            if self._firebase and self._settings.firebase_enabled:
                success = await self._send_via_firebase(
                    device_id, item_type, operation, encrypted, clock, source_id
                )
                if success:
                    transport_used = "firebase"
                    continue

            # Fallback: enqueue for later delivery
            await self._offline_queue.enqueue(
                item_type=item_type,
                operation=operation,
                payload_encrypted=encrypted,
                target_device_ids=[device_id],
                source_device_id=source_id,
                lamport_clock=clock,
            )
            transport_used = "none"

        return transport_used

    async def _send_via_lan(
        self,
        peer: LANPeer,
        item_type: str,
        operation: str,
        encrypted: str,
        clock: int,
        source_id: str,
    ) -> bool:
        """Deliver a sync item directly to a LAN peer."""
        url = f"{peer.address}/api/sync/receive"
        payload = {
            "item_type": item_type,
            "operation": operation,
            "payload_encrypted": encrypted,
            "lamport_clock": clock,
            "source_device_id": source_id,
        }
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                resp = await client.post(url, json=payload)
                if resp.status_code == 200:
                    logger.debug("sync_via_lan", peer=peer.device_id, item_type=item_type)
                    return True
        except (httpx.ConnectError, httpx.TimeoutException) as exc:
            logger.debug("lan_delivery_failed", peer=peer.device_id, error=str(exc))
        return False

    async def _send_via_firebase(
        self,
        device_id: str,
        item_type: str,
        operation: str,
        encrypted: str,
        clock: int,
        source_id: str,
    ) -> bool:
        """Relay a sync item through Firebase Firestore."""
        if not self._firebase:
            return False
        try:
            await self._firebase.push_sync_item(
                target_device_id=device_id,
                item_type=item_type,
                operation=operation,
                payload_encrypted=encrypted,
                lamport_clock=clock,
                source_device_id=source_id,
            )
            logger.debug("sync_via_firebase", device_id=device_id, item_type=item_type)
            return True
        except Exception as exc:
            logger.warning("firebase_delivery_failed", device_id=device_id, error=str(exc))
            return False

    async def _deliver_queue_item(self, item: Any) -> None:
        """Called by OfflineQueue to retry delivery of a queued item."""
        target_ids = json.loads(item.target_device_ids)
        for device_id in target_ids:
            peer = self._lan.get_peer(device_id)
            if peer:
                success = await self._send_via_lan(
                    peer,
                    item.item_type,
                    item.operation,
                    item.payload_encrypted,
                    item.lamport_clock,
                    item.source_device_id,
                )
                if success:
                    return

            if self._firebase and self._settings.firebase_enabled:
                success = await self._send_via_firebase(
                    device_id,
                    item.item_type,
                    item.operation,
                    item.payload_encrypted,
                    item.lamport_clock,
                    item.source_device_id,
                )
                if success:
                    return

        raise RuntimeError(f"All transports failed for device {target_ids}")

    def get_transport_status(self) -> dict[str, Any]:
        return {
            "lan_peers": [p.device_id for p in self._lan.get_peers()],
            "firebase_enabled": self._settings.firebase_enabled,
            "lamport_clock": self._lamport_clock,
        }
