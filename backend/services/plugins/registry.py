"""
Lyra AI OS — Plugin Registry
Validates, stores, and manages plugin manifests and metadata.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import jsonschema

from core.exceptions import PluginLoadError
from core.logging import get_logger
from database import get_db_session
from models.plugin import PluginRecord
from repositories.plugin import PluginRepository

logger = get_logger(__name__)

MANIFEST_SCHEMA = {
    "type": "object",
    "required": ["id", "name", "version", "description"],
    "properties": {
        "id": {"type": "string", "minLength": 3},
        "name": {"type": "string", "minLength": 1},
        "version": {"type": "string"},
        "description": {"type": "string"},
        "author": {"type": "string"},
        "permissions": {"type": "array", "items": {"type": "string"}},
        "dependencies": {"type": "array", "items": {"type": "string"}},
        "commands": {"type": "array"},
        "events": {"type": "array", "items": {"type": "string"}},
        "lifecycle": {"type": "object"},
        "settings": {"type": "object"},
        "update_url": {"type": "string"},
        "min_lyra_version": {"type": "string"},
    },
}


class PluginRegistry:
    """Validates plugin manifests and persists plugin registrations to the database."""

    def validate_manifest(self, manifest: dict[str, Any]) -> None:
        """Validate a manifest against the schema. Raises PluginLoadError on failure."""
        try:
            jsonschema.validate(manifest, MANIFEST_SCHEMA)
        except jsonschema.ValidationError as exc:
            raise PluginLoadError(
                manifest.get("id", "unknown"), f"Invalid manifest: {exc.message}"
            ) from exc

    async def register(
        self, manifest: dict[str, Any], plugin_dir: Path
    ) -> PluginRecord:
        """Register or update a plugin in the database."""
        self.validate_manifest(manifest)
        plugin_id = manifest["id"]

        async with get_db_session() as session:
            repo = PluginRepository(session)
            existing = await repo.get_by_plugin_id(plugin_id)

            if existing:
                record = await repo.update(
                    existing,
                    name=manifest["name"],
                    version=manifest["version"],
                    description=manifest.get("description", ""),
                    author=manifest.get("author", ""),
                    plugin_dir=str(plugin_dir),
                    manifest_json=json.dumps(manifest),
                    permissions_json=json.dumps(manifest.get("permissions", [])),
                    update_url=manifest.get("update_url"),
                )
                logger.info("plugin_registered_updated", plugin_id=plugin_id)
            else:
                record = PluginRecord(
                    plugin_id=plugin_id,
                    name=manifest["name"],
                    version=manifest["version"],
                    description=manifest.get("description", ""),
                    author=manifest.get("author", ""),
                    plugin_dir=str(plugin_dir),
                    manifest_json=json.dumps(manifest),
                    permissions_json=json.dumps(manifest.get("permissions", [])),
                    update_url=manifest.get("update_url"),
                    is_enabled=True,
                )
                record = await repo.create(record)
                logger.info("plugin_registered_new", plugin_id=plugin_id)

        return record

    async def unregister(self, plugin_id: str) -> None:
        """Remove a plugin from the registry."""
        async with get_db_session() as session:
            repo = PluginRepository(session)
            record = await repo.get_by_plugin_id(plugin_id)
            if record:
                await repo.delete(record)
        logger.info("plugin_unregistered", plugin_id=plugin_id)

    async def list_all(self) -> list[PluginRecord]:
        async with get_db_session() as session:
            repo = PluginRepository(session)
            return await repo.get_all()

    async def update_settings(
        self, plugin_id: str, settings: dict[str, Any]
    ) -> None:
        async with get_db_session() as session:
            repo = PluginRepository(session)
            await repo.update_settings(plugin_id, json.dumps(settings))
