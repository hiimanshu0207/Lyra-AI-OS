"""MCP tools — file operations."""
from __future__ import annotations
from pathlib import Path
from typing import Any


async def mcp_list_directory(path: str) -> list[dict[str, Any]]:
    p = Path(path).expanduser().resolve()
    if not p.is_dir():
        raise ValueError(f"Not a directory: {path}")
    entries = []
    for entry in sorted(p.iterdir())[:200]:
        entries.append({
            "name": entry.name,
            "path": str(entry),
            "is_dir": entry.is_dir(),
            "size": entry.stat().st_size if entry.is_file() else 0,
        })
    return entries


async def mcp_read_file(path: str) -> str:
    p = Path(path).expanduser().resolve()
    if not p.exists():
        raise FileNotFoundError(f"File not found: {path}")
    if p.stat().st_size > 10 * 1024 * 1024:
        raise ValueError("File too large (>10MB)")
    return p.read_text(encoding="utf-8", errors="replace")


async def mcp_write_file(path: str, content: str) -> str:
    p = Path(path).expanduser().resolve()
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(content, encoding="utf-8")
    return f"Written {len(content)} chars to {p}"


async def mcp_get_memory(memory_type: str) -> str:
    return f"Memory type '{memory_type}' access via Lyra memory service"
