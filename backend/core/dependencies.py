"""
Lyra AI OS — FastAPI Dependencies
Reusable FastAPI dependency functions injected into route handlers.
"""
from __future__ import annotations

from collections.abc import AsyncGenerator

from fastapi import Depends, Header, HTTPException, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from core.exceptions import AuthenticationError
from database import get_db


# ── Database ──────────────────────────────────────────────────────────────────

async def get_session(db: AsyncSession = Depends(get_db)) -> AsyncGenerator[AsyncSession, None]:
    """Provide a database session to route handlers."""
    yield db


# ── Service Accessors ─────────────────────────────────────────────────────────

def get_provider_router(request: Request):
    """Access the AI provider router from application state."""
    return request.app.state.provider_router


def get_memory_manager(request: Request):
    """Access the memory manager from application state."""
    return request.app.state.memory_manager


def get_plugin_loader(request: Request):
    """Access the plugin loader from application state."""
    return request.app.state.plugin_loader


def get_sync_router(request: Request):
    """Access the hybrid sync router from application state."""
    return request.app.state.hybrid_sync_router


def get_device_registry(request: Request):
    """Access the device registry from application state."""
    return request.app.state.device_registry


def get_audit_service(request: Request):
    """Access the audit service from application state."""
    return request.app.state.audit_service


def get_event_bus(request: Request):
    """Access the global event bus from application state."""
    return request.app.state.event_bus


def get_encryption_service(request: Request):
    """Access the encryption service from application state."""
    return request.app.state.encryption_service


# ── Authentication ────────────────────────────────────────────────────────────

async def get_current_device_id(
    request: Request,
    x_device_id: str | None = Header(default=None),
    x_device_token: str | None = Header(default=None),
) -> str:
    """
    Validate device authentication headers.
    Returns the device ID if valid, raises 401 otherwise.
    Local requests (from the Electron app) are always trusted.
    """
    client_host = request.client.host if request.client else "unknown"

    # Trust local requests unconditionally
    if client_host in ("127.0.0.1", "::1", "localhost"):
        return x_device_id or "local"

    # Remote requests require device auth
    if not x_device_id or not x_device_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Device authentication required",
            headers={"WWW-Authenticate": "DeviceToken"},
        )

    device_registry = request.app.state.device_registry
    try:
        is_valid = await device_registry.validate_device_token(x_device_id, x_device_token)
        if not is_valid:
            raise AuthenticationError("Invalid device token")
        return x_device_id
    except AuthenticationError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=exc.message,
        ) from exc


# ── Pagination ────────────────────────────────────────────────────────────────

class PaginationParams:
    """Common pagination parameters."""

    def __init__(self, skip: int = 0, limit: int = 50) -> None:
        if skip < 0:
            raise HTTPException(status_code=400, detail="skip must be >= 0")
        if not (1 <= limit <= 200):
            raise HTTPException(status_code=400, detail="limit must be between 1 and 200")
        self.skip = skip
        self.limit = limit
