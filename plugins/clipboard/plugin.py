"""
Lyra Plugin — Clipboard Manager
Read, write, clear clipboard and maintain clipboard history.
"""
from __future__ import annotations

import platform
import subprocess
from typing import Any

from services.plugins.sdk import LyraPlugin


class ClipboardPlugin(LyraPlugin):

    def __init__(self, manifest, plugin_dir):
        super().__init__(manifest, plugin_dir)
        self._history: list[dict[str, str]] = []

    async def execute_command(self, command: str, args: dict[str, Any]) -> Any:
        handlers = {
            "get_clipboard": self._get,
            "set_clipboard": self._set,
            "get_clipboard_history": self._get_history,
            "clear_clipboard": self._clear,
        }
        h = handlers.get(command)
        if not h:
            raise ValueError(f"Unknown command: {command}")
        return await h(args)

    def _read_clipboard(self) -> str:
        if platform.system() == "Windows":
            result = subprocess.run(
                ["powershell", "-Command", "Get-Clipboard"],
                capture_output=True, text=True, timeout=5
            )
            return result.stdout.strip()
        return ""

    def _write_clipboard(self, content: str) -> None:
        if platform.system() == "Windows":
            subprocess.run(
                ["powershell", "-Command", f"Set-Clipboard -Value @'\n{content}\n'@"],
                capture_output=True, timeout=5
            )

    async def _get(self, args: dict) -> dict:
        content = self._read_clipboard()
        return {"content": content, "length": len(content)}

    async def _set(self, args: dict) -> dict:
        content = args.get("content", "")
        self._write_clipboard(content)
        limit = int(self.get_setting("history_limit", 50))
        from datetime import datetime
        self._history.insert(0, {"content": content, "time": datetime.now().isoformat()})
        self._history = self._history[:limit]
        if self._context:
            await self._context.emit("clipboard.changed", {"content_length": len(content)})
        return {"set": True, "length": len(content)}

    async def _get_history(self, args: dict) -> list[dict]:
        limit = int(args.get("limit", 20))
        return self._history[:limit]

    async def _clear(self, args: dict) -> dict:
        self._write_clipboard("")
        return {"cleared": True}
