"""
Lyra AI OS — Sync Router
Device pairing, sync push/pull, and status endpoints.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.ext.asyncio import AsyncSession

from core.dependencies import get_current_device_id
from database import get_db
from schemas.sync import (
    DeviceListResponse,
    DevicePairRequest,
    DevicePairResponse,
    DeviceResponse,
    SyncPullRequest,
    SyncPullResponse,
    SyncPushRequest,
    SyncStatusResponse,
)

router = APIRouter(prefix="/api/sync", tags=["sync"])


@router.post("/devices/pair", response_model=DevicePairResponse)
async def pair_device(
    body: DevicePairRequest,
    request: Request,
):
    """Register and pair a new device."""
    device_registry = request.app.state.device_registry
    audit = request.app.state.audit_service

    client_ip = request.client.host if request.client else None
    device, auth_token = await device_registry.register_device(
        device_id=body.device_id,
        device_name=body.device_name,
        device_type=body.device_type,
        platform=body.platform,
        platform_version=body.platform_version,
        app_version=body.app_version,
        public_key=body.public_key,
        firebase_fcm_token=body.firebase_fcm_token,
        ip_address=client_ip,
    )
    await audit.log_device_pair(body.device_id, body.device_name, client_ip)

    return DevicePairResponse(
        device_id=device.device_id,
        auth_token=auth_token,
        server_public_key=None,  # ECDH not implemented in this phase
        paired_at=device.paired_at,
    )


@router.get("/devices", response_model=DeviceListResponse)
async def list_devices(request: Request):
    """List all paired devices."""
    device_registry = request.app.state.device_registry
    devices = await device_registry.list_devices()
    return DeviceListResponse(
        devices=[
            DeviceResponse(
                id=d.id,
                device_id=d.device_id,
                device_name=d.device_name,
                device_type=d.device_type,
                platform=d.platform,
                status=d.status,
                is_trusted=d.is_trusted,
                last_seen_at=d.last_seen_at,
                paired_at=d.paired_at,
            )
            for d in devices
        ],
        total=len(devices),
    )


@router.delete("/devices/{device_id}", status_code=204)
async def unpair_device(device_id: str, request: Request):
    """Remove a paired device."""
    device_registry = request.app.state.device_registry
    await device_registry.remove_device(device_id)


@router.post("/receive")
async def receive_sync_item(request: Request, body: dict):
    """
    Receive a sync item from a peer device (LAN direct delivery endpoint).
    This is called by HybridSyncRouter._send_via_lan on the receiving device.
    """
    # In production: validate device token, decrypt, apply conflict resolution, persist
    # Minimal implementation: acknowledge receipt
    return {
        "received": True,
        "item_type": body.get("item_type"),
        "lamport_clock": body.get("lamport_clock", 0),
    }


@router.get("/status", response_model=SyncStatusResponse)
async def get_sync_status(
    request: Request,
    device_id: str = Depends(get_current_device_id),
):
    """Get the current sync status for this device."""
    sync_router = request.app.state.hybrid_sync_router
    offline_queue = request.app.state.offline_queue
    status = sync_router.get_transport_status()

    from config import get_settings
    return SyncStatusResponse(
        device_id=get_settings().device_id,
        pending_outbound=await offline_queue.count_pending(),
        transport="lan" if status["lan_peers"] else (
            "firebase" if status["firebase_enabled"] else "none"
        ),
        lan_peers=status["lan_peers"],
        firebase_connected=status["firebase_enabled"],
        last_sync_at=None,
    )
