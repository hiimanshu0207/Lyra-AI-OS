"""
Lyra AI OS — Firebase Sync Transport
Relays encrypted sync items through Firebase Firestore when devices are on different networks.
Requires firebase-admin SDK and a service account credentials file.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any

from core.logging import get_logger

logger = get_logger(__name__)


class FirebaseSyncService:
    """
    Firebase Firestore sync relay.
    All payloads are pre-encrypted by the caller (E2E encryption maintained).
    """

    def __init__(self, credentials_path: str, project_id: str) -> None:
        self._credentials_path = credentials_path
        self._project_id = project_id
        self._db = None
        self._initialized = False

    def initialize(self) -> bool:
        """Initialize Firebase Admin SDK. Returns True on success."""
        if not self._credentials_path or not self._project_id:
            logger.warning("firebase_not_configured", reason="Missing credentials or project_id")
            return False
        try:
            import firebase_admin
            from firebase_admin import credentials, firestore

            if not firebase_admin._apps:
                cred = credentials.Certificate(self._credentials_path)
                firebase_admin.initialize_app(cred, {"projectId": self._project_id})

            self._db = firestore.AsyncClient(project=self._project_id)
            self._initialized = True
            logger.info("firebase_initialized", project=self._project_id)
            return True
        except Exception as exc:
            logger.error("firebase_init_failed", error=str(exc))
            return False

    async def push_sync_item(
        self,
        target_device_id: str,
        item_type: str,
        operation: str,
        payload_encrypted: str,
        lamport_clock: int,
        source_device_id: str,
    ) -> None:
        """Write a sync item to Firestore for the target device to pick up."""
        if not self._initialized or not self._db:
            raise RuntimeError("Firebase not initialized")

        doc_ref = (
            self._db.collection("lyra_sync")
            .document(target_device_id)
            .collection("items")
            .document()
        )
        await doc_ref.set({
            "item_type": item_type,
            "operation": operation,
            "payload_encrypted": payload_encrypted,
            "lamport_clock": lamport_clock,
            "source_device_id": source_device_id,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "delivered": False,
        })
        logger.debug(
            "firebase_sync_pushed",
            target=target_device_id,
            item_type=item_type,
        )

    async def pull_sync_items(
        self, device_id: str, since_clock: int = 0
    ) -> list[dict[str, Any]]:
        """Pull all undelivered sync items for this device from Firestore."""
        if not self._initialized or not self._db:
            return []

        collection = (
            self._db.collection("lyra_sync")
            .document(device_id)
            .collection("items")
        )
        query = collection.where("delivered", "==", False)
        if since_clock > 0:
            query = query.where("lamport_clock", ">", since_clock)

        docs = await query.get()
        items = []
        for doc in docs:
            data = doc.to_dict()
            data["id"] = doc.id
            items.append(data)
            # Mark as delivered
            await doc.reference.update({"delivered": True})

        logger.debug("firebase_sync_pulled", device_id=device_id, count=len(items))
        return items

    async def cleanup_delivered(self, device_id: str) -> int:
        """Delete delivered items older than 7 days to keep Firestore clean."""
        if not self._initialized or not self._db:
            return 0
        from datetime import timedelta
        cutoff = (datetime.now(timezone.utc) - timedelta(days=7)).isoformat()
        collection = (
            self._db.collection("lyra_sync")
            .document(device_id)
            .collection("items")
        )
        query = collection.where("delivered", "==", True).where(
            "created_at", "<", cutoff
        )
        docs = await query.get()
        batch = self._db.batch()
        count = 0
        for doc in docs:
            batch.delete(doc.reference)
            count += 1
        if count > 0:
            await batch.commit()
        return count
