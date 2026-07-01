"""
Lyra AI OS — Plugin Loader
Discovers, loads, hot-reloads, and unloads plugins at runtime without restart.
"""
from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path
from typing import Any

from core.events import PluginLoadedEvent, PluginUnloadedEvent, get_event_bus
from core.exceptions import PluginLoadError, PluginNotFoundError
from core.logging import get_logger
from database import get_db_session
from models.plugin import PluginRecord
from repositories.plugin import PluginRepository
from services.plugins.event_bus import PluginEventBus
from services.plugins.registry import PluginRegistry
from services.plugins.sandbox import PluginSandbox
from services.plugins.sdk import LyraPlugin, PluginContext

logger = get_logger(__name__)


class PluginLoader:
    """
    Manages the full lifecycle of plugins:
    - Discovery from the plugins directory
    - Dynamic Python module loading
    - Hot unloading (module removal from sys.modules)
    - Lifecycle hook invocation
    """

    def __init__(
        self,
        plugins_dir: Path,
        registry: PluginRegistry,
        sandbox: PluginSandbox,
        event_bus: PluginEventBus,
    ) -> None:
        self._plugins_dir = plugins_dir
        self._registry = registry
        self._sandbox = sandbox
        self._event_bus = event_bus
        self._global_event_bus = get_event_bus()
        self._loaded_plugins: dict[str, LyraPlugin] = {}
        self._module_names: dict[str, str] = {}  # plugin_id → sys.modules key

    async def load_all(self) -> None:
        """Load all registered and enabled plugins from the database."""
        async with get_db_session() as session:
            repo = PluginRepository(session)
            records = await repo.list_enabled()

        for record in records:
            try:
                await self.load_plugin(record.plugin_id)
            except Exception as exc:
                logger.error(
                    "plugin_auto_load_failed",
                    plugin_id=record.plugin_id,
                    error=str(exc),
                )

    async def discover_and_register(self) -> list[str]:
        """
        Scan the plugins directory and register any new plugins found.
        Returns list of newly registered plugin IDs.
        """
        if not self._plugins_dir.exists():
            logger.warning("plugins_dir_not_found", path=str(self._plugins_dir))
            return []

        registered = []
        for plugin_dir in self._plugins_dir.iterdir():
            if not plugin_dir.is_dir():
                continue
            manifest_path = plugin_dir / "manifest.json"
            if not manifest_path.exists():
                continue

            try:
                manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
                plugin_id = manifest.get("id", "")
                if not plugin_id:
                    continue

                await self._registry.register(manifest, plugin_dir)
                registered.append(plugin_id)
            except Exception as exc:
                logger.warning(
                    "plugin_discovery_failed",
                    dir=plugin_dir.name,
                    error=str(exc),
                )

        logger.info("plugins_discovered", count=len(registered))
        return registered

    async def load_plugin(self, plugin_id: str) -> LyraPlugin:
        """
        Hot-load a plugin by ID.
        If already loaded, returns the existing instance.
        """
        if plugin_id in self._loaded_plugins:
            return self._loaded_plugins[plugin_id]

        async with get_db_session() as session:
            repo = PluginRepository(session)
            record = await repo.get_by_plugin_id(plugin_id)
            if not record:
                raise PluginNotFoundError(plugin_id)

        manifest = json.loads(record.manifest_json)
        plugin_dir = Path(record.plugin_dir)
        plugin_py = plugin_dir / "plugin.py"

        if not plugin_py.exists():
            raise PluginLoadError(plugin_id, f"plugin.py not found in {plugin_dir}")

        # Validate permissions in sandbox
        self._sandbox.validate_manifest(manifest)

        # Dynamic import
        module_name = f"lyra_plugin_{plugin_id.replace('.', '_').replace('-', '_')}"
        try:
            spec = importlib.util.spec_from_file_location(module_name, plugin_py)
            if not spec or not spec.loader:
                raise PluginLoadError(plugin_id, "Cannot create module spec")

            module = importlib.util.module_from_spec(spec)
            sys.modules[module_name] = module
            spec.loader.exec_module(module)
            self._module_names[plugin_id] = module_name
        except Exception as exc:
            raise PluginLoadError(plugin_id, str(exc)) from exc

        # Find the plugin class (first subclass of LyraPlugin in the module)
        plugin_class = None
        for attr_name in dir(module):
            attr = getattr(module, attr_name)
            if (
                isinstance(attr, type)
                and issubclass(attr, LyraPlugin)
                and attr is not LyraPlugin
            ):
                plugin_class = attr
                break

        if not plugin_class:
            raise PluginLoadError(plugin_id, "No LyraPlugin subclass found in plugin.py")

        # Instantiate
        settings = json.loads(record.settings_json or "{}")
        plugin_instance: LyraPlugin = plugin_class(manifest, plugin_dir)

        context = PluginContext(
            plugin_id=plugin_id,
            settings=settings,
            publish_event=self._event_bus.publish,
            log=logger.bind(plugin=plugin_id),
        )
        plugin_instance.set_context(context)

        # Call lifecycle hook
        await plugin_instance.on_load()

        self._loaded_plugins[plugin_id] = plugin_instance

        # Update DB
        async with get_db_session() as session:
            repo = PluginRepository(session)
            await repo.set_loaded(plugin_id, True)

        # Publish global event
        await self._global_event_bus.publish(PluginLoadedEvent(
            plugin_id=plugin_id,
            plugin_name=manifest["name"],
            version=manifest["version"],
        ))

        logger.info("plugin_loaded", plugin_id=plugin_id, version=manifest["version"])
        return plugin_instance

    async def unload_plugin(self, plugin_id: str, reason: str = "user_request") -> None:
        """
        Hot-unload a plugin without restarting Lyra.
        Removes from sys.modules so it can be reloaded fresh.
        """
        plugin = self._loaded_plugins.pop(plugin_id, None)
        if plugin:
            await plugin.on_unload()
            # Clean up plugin event handlers
            self._event_bus.clear_plugin_handlers(plugin_id)

        # Remove module from sys.modules for clean reload
        module_name = self._module_names.pop(plugin_id, None)
        if module_name and module_name in sys.modules:
            del sys.modules[module_name]

        async with get_db_session() as session:
            repo = PluginRepository(session)
            await repo.set_loaded(plugin_id, False)

        await self._global_event_bus.publish(PluginUnloadedEvent(
            plugin_id=plugin_id, reason=reason
        ))
        logger.info("plugin_unloaded", plugin_id=plugin_id, reason=reason)

    async def reload_plugin(self, plugin_id: str) -> LyraPlugin:
        """Unload then load a plugin (hot reload)."""
        await self.unload_plugin(plugin_id, reason="reload")
        return await self.load_plugin(plugin_id)

    async def invoke_command(
        self, plugin_id: str, command: str, args: dict[str, Any]
    ) -> Any:
        """Invoke a command on a loaded plugin with sandbox enforcement."""
        plugin = self._loaded_plugins.get(plugin_id)
        if not plugin:
            raise PluginNotFoundError(plugin_id)

        # Check command exists in manifest
        command_names = [c.get("name") for c in plugin.commands]
        if command not in command_names:
            from core.exceptions import PluginError
            raise PluginError(
                f"Command '{command}' not found in plugin '{plugin_id}'",
                code="PLUGIN_COMMAND_NOT_FOUND",
            )

        return await self._sandbox.execute(plugin, command, args)

    def get_loaded_plugins(self) -> dict[str, LyraPlugin]:
        return dict(self._loaded_plugins)

    def is_loaded(self, plugin_id: str) -> bool:
        return plugin_id in self._loaded_plugins
