"""
Lyra AI OS — Tool Executor
Bridges the AI provider's function-calling output to plugin command execution.

Flow:
  1. build_tool_schemas()     → converts plugin manifests into Gemini-compatible function schemas
  2. extract_tool_calls()     → parses raw Gemini response for function_call parts
  3. execute_tool_calls()     → dispatches each call to plugin_loader.invoke_command()
  4. format_tool_result()     → returns a human-readable summary to stream back to the user
"""
from __future__ import annotations

import json
from typing import Any

from core.logging import get_logger

logger = get_logger(__name__)

# Plugin commands that map directly to Gemini function declarations
# Type mapping from manifest arg types → JSON Schema types
_TYPE_MAP = {
    "string": "STRING",
    "number": "NUMBER",
    "integer": "INTEGER",
    "boolean": "BOOLEAN",
    "array": "ARRAY",
    "object": "OBJECT",
}


def build_tool_schemas(plugin_loader: Any) -> list[dict[str, Any]]:
    """
    Convert all loaded plugin commands into Gemini function declaration schemas.
    Returns a list ready to pass to genai.GenerativeModel(tools=[...]).
    """
    tools: list[dict[str, Any]] = []
    loaded = plugin_loader.get_loaded_plugins()

    for plugin_id, plugin in loaded.items():
        for cmd in plugin.commands:
            cmd_name = cmd.get("name", "")
            if not cmd_name:
                continue

            # Build a flat, unique function name: pluginid__cmdname
            # e.g.  com_lyra_system_control__open_app
            safe_plugin = plugin_id.replace(".", "_").replace("-", "_")
            fn_name = f"{safe_plugin}__{cmd_name}"

            # Build parameter schema from manifest args
            args_spec: dict[str, Any] = cmd.get("args", {})
            properties: dict[str, Any] = {}
            required: list[str] = []

            for arg_name, arg_type in args_spec.items():
                json_type = _TYPE_MAP.get(str(arg_type).lower(), "STRING")
                properties[arg_name] = {"type": json_type}
                required.append(arg_name)

            fn_decl: dict[str, Any] = {
                "name": fn_name,
                "description": cmd.get("description", f"Execute {cmd_name} on {plugin.name}"),
            }

            if properties:
                fn_decl["parameters"] = {
                    "type": "OBJECT",
                    "properties": properties,
                }
                if required:
                    fn_decl["parameters"]["required"] = required

            tools.append(fn_decl)
            logger.debug("tool_schema_built", fn_name=fn_name)

    logger.info("tool_schemas_built", count=len(tools))
    return tools


def parse_fn_name(fn_name: str) -> tuple[str, str]:
    """
    Parse a Gemini function name back into (plugin_id, command).
    e.g. 'com_lyra_system_control__open_app' → ('com.lyra.system-control', 'open_app')
    """
    if "__" not in fn_name:
        return "", fn_name

    plugin_part, cmd = fn_name.rsplit("__", 1)
    # Reverse the safe-name transformation (best-effort; dots and hyphens both became _)
    # We match against loaded plugin IDs to find the right one.
    return plugin_part, cmd


def resolve_plugin_id(fn_name: str, plugin_loader: Any) -> tuple[str, str]:
    """
    Find the actual plugin_id and command name for a Gemini function call.
    Uses the loaded plugin registry for exact matching.
    """
    loaded = plugin_loader.get_loaded_plugins()
    if "__" not in fn_name:
        return "", fn_name

    _, cmd = fn_name.rsplit("__", 1)
    prefix = fn_name[: fn_name.rfind("__")]

    # Try to match prefix against known plugin IDs
    for plugin_id in loaded:
        safe_id = plugin_id.replace(".", "_").replace("-", "_")
        if safe_id == prefix:
            return plugin_id, cmd

    logger.warning("plugin_id_not_resolved", fn_name=fn_name, prefix=prefix)
    return "", cmd


async def execute_tool_calls(
    tool_calls: list[dict[str, Any]],
    plugin_loader: Any,
) -> list[dict[str, Any]]:
    """
    Execute a list of tool calls (from Gemini function_call parts).
    Returns a list of {fn_name, result, error} dicts.
    """
    results = []
    for tc in tool_calls:
        fn_name = tc.get("name", "")
        args = tc.get("args", {})

        plugin_id, command = resolve_plugin_id(fn_name, plugin_loader)

        if not plugin_id:
            results.append({
                "fn_name": fn_name,
                "error": f"No plugin found for function '{fn_name}'",
            })
            continue

        try:
            result = await plugin_loader.invoke_command(plugin_id, command, args)
            logger.info(
                "tool_executed",
                fn_name=fn_name,
                plugin_id=plugin_id,
                command=command,
                args=args,
                result=result,
            )
            results.append({"fn_name": fn_name, "result": result})
        except Exception as exc:
            logger.error(
                "tool_execution_failed",
                fn_name=fn_name,
                plugin_id=plugin_id,
                command=command,
                error=str(exc),
            )
            results.append({"fn_name": fn_name, "error": str(exc)})

    return results


def format_tool_results(tool_results: list[dict[str, Any]]) -> str:
    """
    Format executed tool results into a concise user-facing message.
    """
    parts = []
    for tr in tool_results:
        fn = tr["fn_name"]
        # Extract the command part for a friendly label
        cmd = fn.rsplit("__", 1)[-1] if "__" in fn else fn

        if "error" in tr:
            parts.append(f"❌ `{cmd}` failed: {tr['error']}")
        else:
            result = tr["result"]
            if isinstance(result, dict):
                if result.get("success") is False:
                    parts.append(f"❌ `{cmd}`: {result.get('error', 'Failed')}")
                elif result.get("success") is True:
                    launched = result.get("launched", "")
                    parts.append(f"✅ `{cmd}`: launched {launched}" if launched else f"✅ `{cmd}`: done")
                elif "path" in result:
                    parts.append(f"✅ `{cmd}`: saved to {result['path']}")
                else:
                    # Generic dict result — compact JSON
                    parts.append(f"✅ `{cmd}`: {json.dumps(result)}")
            else:
                parts.append(f"✅ `{cmd}`: {result}")

    return "\n".join(parts)
