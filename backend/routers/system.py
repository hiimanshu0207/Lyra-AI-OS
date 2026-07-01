"""
Lyra AI OS — System Router
Health check, app info, and settings endpoints.
"""
from __future__ import annotations

import platform
import sys
from datetime import datetime, timezone

from fastapi import APIRouter, Request

from config import get_settings

router = APIRouter(prefix="/api/system", tags=["system"])


@router.get("/health")
async def health_check(request: Request):
    """Health check endpoint. Returns OK when the backend is ready."""
    return {
        "status": "ok",
        "app": get_settings().app_name,
        "version": get_settings().app_version,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


@router.get("/info")
async def get_info():
    """Return application metadata."""
    settings = get_settings()
    return {
        "app_name": settings.app_name,
        "version": settings.app_version,
        "environment": settings.environment.value,
        "python_version": sys.version,
        "platform": platform.system(),
        "device_id": settings.device_id,
        "device_name": settings.device_name,
        "memory_enabled": settings.memory_enabled,
        "sync_enabled": settings.sync_enabled,
        "plugins_enabled": settings.plugins_enabled,
        "mcp_enabled": settings.mcp_enabled,
    }


@router.get("/providers/status")
async def get_providers_status(request: Request):
    """Return health status of all AI providers."""
    provider_router = request.app.state.provider_router
    health = provider_router.get_all_health()
    return {
        "providers": [
            {
                "name": h.provider_name,
                "is_available": h.is_available,
                "is_configured": h.is_configured,
                "latency_ms": h.latency_ms,
                "error": h.error,
                "models": h.models,
            }
            for h in health.values()
        ],
        "active_provider": provider_router.get_active_provider(),
        "routing_order": [p.value for p in get_settings().provider_priority],
    }


@router.post("/providers/switch")
async def switch_provider(request: Request, body: dict):
    """Switch the active AI provider."""
    provider_name = body.get("provider", "")
    conversation_id = body.get("conversation_id")
    provider_router = request.app.state.provider_router
    health = await provider_router.switch_provider(provider_name, conversation_id)
    return {
        "switched_to": provider_name,
        "available": health.is_available,
        "latency_ms": health.latency_ms,
    }


@router.get("/sync/status")
async def get_sync_status(request: Request):
    """Return the current sync transport status."""
    sync_router = request.app.state.hybrid_sync_router
    offline_queue = request.app.state.offline_queue
    status = sync_router.get_transport_status()
    status["pending_queue"] = await offline_queue.count_pending()
    return status
