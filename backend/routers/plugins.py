"""
Lyra AI OS — Plugins Router
List, load, unload, invoke commands, and manage plugin settings.
"""
from __future__ import annotations

import json
import time

from fastapi import APIRouter, Depends, HTTPException, Request

from schemas.plugin import (
    PluginCommandInvoke,
    PluginCommandResult,
    PluginListResponse,
    PluginResponse,
    PluginSettingsUpdate,
)

router = APIRouter(prefix="/api/plugins", tags=["plugins"])


def _build_plugin_response(record) -> PluginResponse:
    manifest = json.loads(record.manifest_json)
    settings = json.loads(record.settings_json or "{}")
    permissions = json.loads(record.permissions_json or "[]")
    return PluginResponse(
        id=record.id,
        plugin_id=record.plugin_id,
        name=record.name,
        version=record.version,
        description=record.description,
        author=record.author,
        is_enabled=record.is_enabled,
        is_loaded=record.is_loaded,
        load_error=record.load_error,
        permissions=permissions,
        commands=manifest.get("commands", []),
        settings=settings,
        installed_at=record.installed_at,
    )


@router.get("/", response_model=PluginListResponse)
async def list_plugins(request: Request):
    registry = request.app.state.plugin_registry
    loader = request.app.state.plugin_loader
    records = await registry.list_all()
    plugins = [_build_plugin_response(r) for r in records]
    return PluginListResponse(
        plugins=plugins,
        total=len(plugins),
        loaded=sum(1 for p in plugins if p.is_loaded),
    )


@router.post("/{plugin_id}/load", response_model=PluginResponse)
async def load_plugin(plugin_id: str, request: Request):
    """Hot-load a plugin without restarting."""
    loader = request.app.state.plugin_loader
    try:
        plugin = await loader.load_plugin(plugin_id)
        registry = request.app.state.plugin_registry
        records = await registry.list_all()
        record = next((r for r in records if r.plugin_id == plugin_id), None)
        if record:
            return _build_plugin_response(record)
        raise HTTPException(status_code=404, detail="Plugin not found after load")
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/{plugin_id}/unload")
async def unload_plugin(plugin_id: str, request: Request):
    """Hot-unload a plugin without restarting."""
    loader = request.app.state.plugin_loader
    await loader.unload_plugin(plugin_id, reason="user_request")
    return {"unloaded": plugin_id}


@router.post("/{plugin_id}/reload")
async def reload_plugin(plugin_id: str, request: Request):
    """Reload a plugin (unload + load)."""
    loader = request.app.state.plugin_loader
    await loader.reload_plugin(plugin_id)
    return {"reloaded": plugin_id}


@router.post("/{plugin_id}/invoke", response_model=PluginCommandResult)
async def invoke_plugin_command(
    plugin_id: str,
    body: PluginCommandInvoke,
    request: Request,
):
    """Invoke a plugin command."""
    loader = request.app.state.plugin_loader
    audit = request.app.state.audit_service

    start = time.perf_counter()
    try:
        result = await loader.invoke_command(plugin_id, body.command, body.args)
        duration_ms = (time.perf_counter() - start) * 1000
        await audit.log_plugin_invocation(plugin_id, body.command, "success")
        return PluginCommandResult(
            plugin_id=plugin_id,
            command=body.command,
            result=result,
            duration_ms=duration_ms,
        )
    except Exception as exc:
        duration_ms = (time.perf_counter() - start) * 1000
        await audit.log_plugin_invocation(plugin_id, body.command, "error", str(exc))
        return PluginCommandResult(
            plugin_id=plugin_id,
            command=body.command,
            result=None,
            error=str(exc),
            duration_ms=duration_ms,
        )


@router.put("/{plugin_id}/settings")
async def update_plugin_settings(
    plugin_id: str,
    body: PluginSettingsUpdate,
    request: Request,
):
    """Update user settings for a plugin. Calls on_settings_change lifecycle hook."""
    loader = request.app.state.plugin_loader
    registry = request.app.state.plugin_registry

    await registry.update_settings(plugin_id, body.settings)

    # Call lifecycle hook if plugin is loaded
    plugin = loader.get_loaded_plugins().get(plugin_id)
    if plugin:
        await plugin.on_settings_change(body.settings)

    return {"updated": plugin_id, "settings": body.settings}
