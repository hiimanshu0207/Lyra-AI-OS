"""MCP tools — shell command execution."""
from __future__ import annotations
import asyncio
import shlex
from typing import Any


async def mcp_run_shell(command: str, timeout_seconds: int = 30) -> dict[str, Any]:
    """Execute a shell command safely with timeout."""
    try:
        process = await asyncio.create_subprocess_shell(
            command,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        stdout, stderr = await asyncio.wait_for(
            process.communicate(), timeout=float(timeout_seconds)
        )
        return {
            "stdout": stdout.decode("utf-8", errors="replace"),
            "stderr": stderr.decode("utf-8", errors="replace"),
            "exit_code": process.returncode,
            "command": command,
        }
    except asyncio.TimeoutError:
        return {
            "stdout": "",
            "stderr": f"Command timed out after {timeout_seconds}s",
            "exit_code": -1,
            "command": command,
        }
    except Exception as exc:
        return {
            "stdout": "",
            "stderr": str(exc),
            "exit_code": -1,
            "command": command,
        }
