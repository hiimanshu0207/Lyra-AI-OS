"""
Lyra AI OS — Sync Schemas
"""
from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class DevicePairRequest(BaseModel):
    device_id: str
    device_name: str
    device_type: str = "unknown"
    platform: str
    platform_version: str | None = None
    app_version: str | None = None
    public_key: str | None = None
    firebase_fcm_token: str | None = None


class DevicePairResponse(BaseModel):
    device_id: str
    auth_token: str
    server_public_key: str | None = None
    paired_at: datetime | None = None


class DeviceResponse(BaseModel):
    id: str
    device_id: str
    device_name: str
    device_type: str
    platform: str
    status: str
    is_trusted: bool
    last_seen_at: datetime | None = None
    paired_at: datetime | None = None


class DeviceListResponse(BaseModel):
    devices: list[DeviceResponse]
    total: int


class SyncPushRequest(BaseModel):
    item_type: str
    operation: str
    payload: dict[str, Any]
    target_device_ids: list[str] | None = None


class SyncPullRequest(BaseModel):
    since_clock: int = 0


class SyncPullResponse(BaseModel):
    items: list[dict[str, Any]]
    count: int


class SyncStatusResponse(BaseModel):
    device_id: str
    pending_outbound: int
    transport: str
    lan_peers: list[str]
    firebase_connected: bool
    last_sync_at: datetime | None = None
