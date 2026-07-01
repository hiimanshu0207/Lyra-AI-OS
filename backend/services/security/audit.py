"""
Lyra AI OS — Audit Service
Writes immutable audit log entries for all security-relevant actions.
"""
from __future__ import annotations

import json
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from core.logging import get_logger
from database import get_db_session
from models.audit import AuditLog
from repositories.audit import AuditRepository

logger = get_logger(__name__)


class AuditService:
    """
    Records security events to the immutable audit log.
    Can be called from anywhere in the application.
    Uses its own DB session to avoid transaction coupling.
    """

    async def log(
        self,
        action: str,
        resource: str,
        resource_id: str | None = None,
        actor: str = "user",
        actor_device_id: str | None = None,
        outcome: str = "success",
        ip_address: str | None = None,
        user_agent: str | None = None,
        request_id: str | None = None,
        metadata: dict[str, Any] | None = None,
        error_message: str | None = None,
    ) -> None:
        """Write an audit log entry. Failures are logged but not raised."""
        entry = AuditLog(
            action=action,
            resource=resource,
            resource_id=resource_id,
            actor=actor,
            actor_device_id=actor_device_id,
            outcome=outcome,
            ip_address=ip_address,
            user_agent=user_agent,
            request_id=request_id,
            metadata_json=json.dumps(metadata or {}),
            error_message=error_message,
        )
        try:
            async with get_db_session() as session:
                repo = AuditRepository(session)
                await repo.create(entry)
        except Exception as exc:
            # Audit failures must never crash the application
            logger.error(
                "audit_write_failed",
                action=action,
                resource=resource,
                error=str(exc),
            )

        logger.info(
            "audit_event",
            action=action,
            resource=resource,
            resource_id=resource_id,
            actor=actor,
            outcome=outcome,
        )

    # ── Convenience helpers ───────────────────────────────────────────────────

    async def log_ai_request(
        self,
        provider: str,
        model: str,
        conversation_id: str,
        token_count: int,
        device_id: str | None = None,
    ) -> None:
        await self.log(
            action="ai.request",
            resource="conversation",
            resource_id=conversation_id,
            actor_device_id=device_id,
            metadata={"provider": provider, "model": model, "tokens": token_count},
        )

    async def log_plugin_invocation(
        self,
        plugin_id: str,
        command: str,
        outcome: str = "success",
        error: str | None = None,
    ) -> None:
        await self.log(
            action="plugin.invoke",
            resource="plugin",
            resource_id=plugin_id,
            outcome=outcome,
            metadata={"command": command},
            error_message=error,
        )

    async def log_device_pair(
        self, device_id: str, device_name: str, ip: str | None = None
    ) -> None:
        await self.log(
            action="device.pair",
            resource="device",
            resource_id=device_id,
            ip_address=ip,
            metadata={"device_name": device_name},
        )

    async def log_sync_event(
        self,
        item_type: str,
        operation: str,
        device_id: str,
        outcome: str = "success",
    ) -> None:
        await self.log(
            action=f"sync.{operation}",
            resource="sync_item",
            actor_device_id=device_id,
            outcome=outcome,
            metadata={"item_type": item_type},
        )

    async def log_security_event(
        self,
        event: str,
        details: str,
        outcome: str = "denied",
        ip: str | None = None,
    ) -> None:
        await self.log(
            action=f"security.{event}",
            resource="security",
            outcome=outcome,
            ip_address=ip,
            error_message=details,
        )
