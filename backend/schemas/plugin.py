"""
Lyra AI OS — Plugin Schemas
"""
from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel


class PluginResponse(BaseModel):
    id: str
    plugin_id: str
    name: str
    version: str
    description: str
    author: str | None = None
    is_enabled: bool
    is_loaded: bool
    load_error: str | None = None
    permissions: list[str]
    commands: list[dict[str, Any]]
    settings: dict[str, Any]
    installed_at: datetime | None = None


class PluginListResponse(BaseModel):
    plugins: list[PluginResponse]
    total: int
    loaded: int


class PluginCommandInvoke(BaseModel):
    command: str
    args: dict[str, Any] = {}


class PluginCommandResult(BaseModel):
    plugin_id: str
    command: str
    result: Any = None
    error: str | None = None
    duration_ms: float


class PluginSettingsUpdate(BaseModel):
    settings: dict[str, Any]
