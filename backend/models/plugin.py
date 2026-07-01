"""
Lyra AI OS — Plugin Record ORM Model
"""
from __future__ import annotations

from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import Boolean, DateTime, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from database import Base


class PluginRecord(Base):
    __tablename__ = "plugins"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid4())
    )
    plugin_id: Mapped[str] = mapped_column(String(200), nullable=False, unique=True, index=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    version: Mapped[str] = mapped_column(String(50), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    author: Mapped[str | None] = mapped_column(String(200), nullable=True)
    plugin_dir: Mapped[str] = mapped_column(String(500), nullable=False)
    manifest_json: Mapped[str] = mapped_column(Text, nullable=False)  # Full manifest JSON
    settings_json: Mapped[str | None] = mapped_column(Text, nullable=True)  # User settings JSON
    permissions_json: Mapped[str | None] = mapped_column(Text, nullable=True)  # Granted permissions
    is_enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    is_loaded: Mapped[bool] = mapped_column(Boolean, default=False)
    load_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    update_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    installed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )

    def __repr__(self) -> str:
        return f"<PluginRecord plugin_id={self.plugin_id!r} version={self.version!r}>"
