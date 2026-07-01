"""
Lyra AI OS — Plugin Sandbox
Enforces permissions and restricts dangerous operations for plugin execution.
"""
from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

from core.exceptions import PluginPermissionError, PluginSandboxError
from core.logging import get_logger

logger = get_logger(__name__)

# Permissions that require explicit user confirmation before executing
DESTRUCTIVE_PERMISSIONS = {
    "filesystem.delete",
    "shell.execute",
    "system.shutdown",
    "system.reboot",
}

# All recognized permissions
ALL_PERMISSIONS = {
    "filesystem.read",
    "filesystem.write",
    "filesystem.delete",
    "clipboard.read",
    "clipboard.write",
    "network.http",
    "network.internal",
    "system.notifications",
    "system.volume",
    "system.brightness",
    "system.screenshot",
    "shell.execute",
    "calendar.read",
    "calendar.write",
    "contacts.read",
    "memory.read",
    "memory.write",
}


class PluginSandbox:
    """
    Enforces plugin permission model.
    Validates manifests and wraps command execution with permission checks.
    """

    def __init__(self, sandbox_enabled: bool = True) -> None:
        self._sandbox_enabled = sandbox_enabled
        # confirmation_callback: set by UI to show confirmation dialog
        self._confirmation_callback: Any = None

    def set_confirmation_callback(self, callback: Any) -> None:
        """Register a callback that asks the user to confirm destructive actions."""
        self._confirmation_callback = callback

    def validate_manifest(self, manifest: dict[str, Any]) -> None:
        """Validate that a plugin manifest only requests known permissions."""
        if not self._sandbox_enabled:
            return

        unknown = set(manifest.get("permissions", [])) - ALL_PERMISSIONS
        if unknown:
            raise PluginSandboxError(
                manifest.get("id", "unknown"),
                f"Unknown permissions requested: {unknown}",
            )

    def check_permission(self, plugin_id: str, permission: str, plugin_permissions: list[str]) -> None:
        """Raise PluginPermissionError if the plugin doesn't have the permission."""
        if not self._sandbox_enabled:
            return
        if permission not in plugin_permissions:
            raise PluginPermissionError(plugin_id, permission)

    async def execute(
        self,
        plugin: Any,  # LyraPlugin
        command: str,
        args: dict[str, Any],
        timeout: float = 30.0,
    ) -> Any:
        """
        Execute a plugin command with timeout and error isolation.
        For destructive commands, asks for user confirmation first.
        """
        # Check if this command requires a destructive permission
        if self._sandbox_enabled:
            await self._check_destructive(plugin, command)

        try:
            result = await asyncio.wait_for(
                plugin.execute_command(command, args),
                timeout=timeout,
            )
            logger.info(
                "plugin_command_executed",
                plugin_id=plugin.plugin_id,
                command=command,
            )
            return result
        except asyncio.TimeoutError:
            raise PluginSandboxError(
                plugin.plugin_id,
                f"Command '{command}' timed out after {timeout}s",
            )
        except (PluginPermissionError, PluginSandboxError):
            raise
        except Exception as exc:
            logger.error(
                "plugin_command_error",
                plugin_id=plugin.plugin_id,
                command=command,
                error=str(exc),
            )
            raise

    async def _check_destructive(self, plugin: Any, command: str) -> None:
        """Check if any of the plugin's permissions are destructive for this command."""
        destructive_needed = DESTRUCTIVE_PERMISSIONS & set(plugin.permissions)
        if not destructive_needed:
            return

        # If a confirmation callback is set, ask the user
        if self._confirmation_callback:
            confirmed = await self._confirmation_callback(
                plugin_id=plugin.plugin_id,
                plugin_name=plugin.name,
                command=command,
                permissions=list(destructive_needed),
            )
            if not confirmed:
                raise PluginPermissionError(
                    plugin.plugin_id,
                    f"User denied destructive action for command '{command}'",
                )
