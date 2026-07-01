"""MCP tools — clipboard."""
from __future__ import annotations
import platform
import subprocess


async def mcp_get_clipboard() -> str:
    if platform.system() == "Windows":
        result = subprocess.run(
            ["powershell", "-Command", "Get-Clipboard"],
            capture_output=True, text=True, timeout=5
        )
        return result.stdout.strip()
    return ""


async def mcp_set_clipboard(content: str) -> str:
    if platform.system() == "Windows":
        subprocess.run(
            ["powershell", "-Command", f"Set-Clipboard -Value '{content}'"],
            capture_output=True, timeout=5
        )
    return f"Clipboard set to: {content[:100]}{'...' if len(content) > 100 else ''}"
