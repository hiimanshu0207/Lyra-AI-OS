"""
Lyra AI OS — Memory Item ORM Model
Stores all types of long-term AI memory with semantic embedding vectors.
"""
from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from uuid import uuid4

from sqlalchemy import Boolean, DateTime, Float, Integer, LargeBinary, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from database import Base


class MemoryType(str, Enum):
    CONVERSATION_SUMMARY = "conversation_summary"
    USER_PREFERENCE = "user_preference"
    FREQUENT_COMMAND = "frequent_command"
    DEVICE_HISTORY = "device_history"
    INSTALLED_APP = "installed_app"
    CONTACT = "contact"
    CLIPBOARD_ITEM = "clipboard_item"
    TASK = "task"
    FACT = "fact"
    CUSTOM = "custom"


class MemoryItem(Base):
    __tablename__ = "memory_items"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid4())
    )
    memory_type: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    summary: Mapped[str | None] = mapped_column(String(500), nullable=True)
    # Embedding stored as raw bytes (float32 array, serialized with numpy)
    embedding: Mapped[bytes | None] = mapped_column(LargeBinary, nullable=True)
    importance_score: Mapped[float] = mapped_column(Float, default=0.5)
    access_count: Mapped[int] = mapped_column(Integer, default=0)
    source_conversation_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    source_device_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    tags: Mapped[str | None] = mapped_column(String(500), nullable=True)  # JSON array
    metadata_json: Mapped[str | None] = mapped_column(Text, nullable=True)  # JSON object
    is_pinned: Mapped[bool] = mapped_column(Boolean, default=False)
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_accessed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), index=True
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )

    def __repr__(self) -> str:
        return f"<MemoryItem id={self.id!r} type={self.memory_type!r}>"
