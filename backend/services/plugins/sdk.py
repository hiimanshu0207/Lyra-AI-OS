"""
Lyra AI OS — Plugin SDK Base Class
All plugins extend LyraPlugin. The Plugin Loader calls lifecycle hooks.
"""
from __future__ import annotations

import json
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any, Callable

from core.logging import get_logger

logger = get_logger(__name__)


class PluginContext:
    """
    Sandboxed context object passed to plugins.
    Provides controlled access to Lyra APIs without exposing internals.
    """

    def __init__(
        self,
        plugin_id: str,
        settings: dict[str, Any],
        publish_event: Callable,
        log: Any,
    ) -> None:
        self.plugin_id = plugin_id
        self.settings = settings
        self._publish_event = publish_event
        self.log = log

    async def emit(self, event_name: str, data: dict[str, Any]) -> None:
        """Emit a plugin event to subscribers."""
        await self._publish_event(event_name, self.plugin_id, data)


class LyraPlugin(ABC):
    """
    Base class for all Lyra plugins.
    Plugins are discovered from their directory, loaded dynamically,
    and managed by the PluginLoader.
    """

    def __init__(self, manifest: dict[str, Any], plugin_dir: Path) -> None:
        self._manifest = manifest
        self._plugin_dir = plugin_dir
        self._context: PluginContext | None = None
        self._loaded = False

    @property
    def plugin_id(self) -> str:
        return self._manifest["id"]

    @property
    def name(self) -> str:
        return self._manifest["name"]

    @property
    def version(self) -> str:
        return self._manifest["version"]

    @property
    def permissions(self) -> list[str]:
        return self._manifest.get("permissions", [])

    @property
    def commands(self) -> list[dict[str, Any]]:
        return self._manifest.get("commands", [])

    @property
    def events(self) -> list[str]:
        return self._manifest.get("events", [])

    @property
    def is_loaded(self) -> bool:
        return self._loaded

    def set_context(self, context: PluginContext) -> None:
        self._context = context

    # ── Lifecycle Hooks ───────────────────────────────────────────────────────

    async def on_load(self) -> None:
        """Called when the plugin is loaded. Override to initialize resources."""
        self._loaded = True
        logger.info("plugin_loaded", plugin_id=self.plugin_id, version=self.version)

    async def on_unload(self) -> None:
        """Called before the plugin is unloaded. Override to clean up."""
        self._loaded = False
        logger.info("plugin_unloaded", plugin_id=self.plugin_id)

    async def on_settings_change(self, new_settings: dict[str, Any]) -> None:
        """Called when user updates plugin settings."""
        if self._context:
            self._context.settings.update(new_settings)
        logger.info("plugin_settings_changed", plugin_id=self.plugin_id)

    async def on_update(self, new_version: str) -> None:
        """Called after a plugin update is applied."""
        logger.info(
            "plugin_updated",
            plugin_id=self.plugin_id,
            old_version=self.version,
            new_version=new_version,
        )

    # ── Command Dispatch ──────────────────────────────────────────────────────

    @abstractmethod
    async def execute_command(
        self, command: str, args: dict[str, Any]
    ) -> Any:
        """
        Execute a named command from the plugin's command list.
        Must be implemented by all plugins.
        """

    # ── Helpers ───────────────────────────────────────────────────────────────

    def get_setting(self, key: str, default: Any = None) -> Any:
        if self._context:
            return self._context.settings.get(key, default)
        return default

    def read_data_file(self, filename: str) -> str:
        """Read a file from the plugin's data directory."""
        path = self._plugin_dir / filename
        if not path.exists():
            raise FileNotFoundError(f"Plugin data file not found: {filename}")
        return path.read_text(encoding="utf-8")

    def has_permission(self, permission: str) -> bool:
        return permission in self.permissions
