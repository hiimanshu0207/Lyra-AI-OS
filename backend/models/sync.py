"""
Lyra AI OS — Sync Queue and Device ORM Models
"""
from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from uuid import uuid4

from sqlalchemy import Boolean, DateTime, Float, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from database import Base


class SyncStatus(str, Enum):
    PENDING = "pending"
    IN_FLIGHT = "in_flight"
    SYNCED = "synced"
    FAILED = "failed"
    CONFLICT = "conflict"


class SyncOperation(str, Enum):
    CREATE = "create"
    UPDATE = "update"
    DELETE = "delete"


class DeviceStatus(str, Enum):
    ONLINE = "online"
    OFFLINE = "offline"
    UNKNOWN = "unknown"


class SyncQueueItem(Base):
    """Offline sync queue — persists items until they can be delivered."""
    __tablename__ = "sync_queue"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid4())
    )
    item_type: Mapped[str] = mapped_column(
        String(50), nullable=False, index=True
    )  # "clipboard", "memory", "conversation", "file_meta"
    operation: Mapped[str] = mapped_column(String(20), nullable=False)  # SyncOperation
    payload_encrypted: Mapped[str] = mapped_column(Text, nullable=False)  # Base64 AES-GCM
    target_device_ids: Mapped[str] = mapped_column(Text, nullable=False)  # JSON array, empty = broadcast
    source_device_id: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default=SyncStatus.PENDING, index=True
    )
    retry_count: Mapped[int] = mapped_column(Integer, default=0)
    max_retries: Mapped[int] = mapped_column(Integer, default=5)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    lamport_clock: Mapped[int] = mapped_column(Integer, default=0)  # For CRDT ordering
    vector_clock_json: Mapped[str | None] = mapped_column(Text, nullable=True)  # JSON
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), index=True
    )
    synced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    def __repr__(self) -> str:
        return f"<SyncQueueItem id={self.id!r} type={self.item_type!r} status={self.status!r}>"


class DeviceRecord(Base):
    """Registry of all known paired devices."""
    __tablename__ = "devices"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid4())
    )
    device_id: Mapped[str] = mapped_column(String(64), nullable=False, unique=True, index=True)
    device_name: Mapped[str] = mapped_column(String(200), nullable=False)
    device_type: Mapped[str] = mapped_column(String(50), nullable=False, default="unknown")
    platform: Mapped[str] = mapped_column(String(50), nullable=False, default="unknown")
    platform_version: Mapped[str | None] = mapped_column(String(50), nullable=True)
    app_version: Mapped[str | None] = mapped_column(String(50), nullable=True)
    public_key: Mapped[str | None] = mapped_column(Text, nullable=True)  # ECDH public key (PEM)
    auth_token_hash: Mapped[str | None] = mapped_column(String(128), nullable=True)
    last_seen_ip: Mapped[str | None] = mapped_column(String(45), nullable=True)
    last_seen_port: Mapped[int | None] = mapped_column(Integer, nullable=True)
    firebase_fcm_token: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(20), default=DeviceStatus.UNKNOWN)
    is_trusted: Mapped[bool] = mapped_column(Boolean, default=False)
    lamport_clock: Mapped[int] = mapped_column(Integer, default=0)
    last_sync_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    paired_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )
    last_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )

    def __repr__(self) -> str:
        return f"<DeviceRecord device_id={self.device_id!r} name={self.device_name!r}>"
