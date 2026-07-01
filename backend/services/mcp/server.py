"""
Lyra AI OS — FastMCP Server
Exposes Lyra's capabilities as Model Context Protocol tools.
Any MCP-compatible AI client can connect and use Lyra as a tool server.
"""
from __future__ import annotations

from mcp.server.fastmcp import FastMCP
from core.logging import get_logger

logger = get_logger(__name__)

# Global MCP server instance
mcp = FastMCP("Lyra AI OS")


# ── File Operations ───────────────────────────────────────────────────────────

@mcp.tool()
async def list_directory(path: str) -> list[dict]:
    """List files and subdirectories in a given path."""
    from services.mcp.tools.file_ops import mcp_list_directory
    return await mcp_list_directory(path)


@mcp.tool()
async def read_file(path: str) -> str:
    """Read the contents of a file."""
    from services.mcp.tools.file_ops import mcp_read_file
    return await mcp_read_file(path)


@mcp.tool()
async def write_file(path: str, content: str) -> str:
    """Write content to a file, creating it if it doesn't exist."""
    from services.mcp.tools.file_ops import mcp_write_file
    return await mcp_write_file(path, content)


# ── Web Search ────────────────────────────────────────────────────────────────

@mcp.tool()
async def web_search(query: str, max_results: int = 5) -> list[dict]:
    """Search the web using DuckDuckGo. Returns titles, URLs, and snippets."""
    from services.mcp.tools.web_search import mcp_web_search
    return await mcp_web_search(query, max_results)


@mcp.tool()
async def fetch_webpage(url: str) -> str:
    """Fetch and extract the text content of a webpage."""
    from services.mcp.tools.web_search import mcp_fetch_webpage
    return await mcp_fetch_webpage(url)


# ── Clipboard ─────────────────────────────────────────────────────────────────

@mcp.tool()
async def get_clipboard() -> str:
    """Get the current clipboard content."""
    from services.mcp.tools.clipboard import mcp_get_clipboard
    return await mcp_get_clipboard()


@mcp.tool()
async def set_clipboard(content: str) -> str:
    """Set the clipboard content."""
    from services.mcp.tools.clipboard import mcp_set_clipboard
    return await mcp_set_clipboard(content)


# ── Notifications ─────────────────────────────────────────────────────────────

@mcp.tool()
async def send_notification(title: str, message: str) -> str:
    """Send a desktop notification to the user."""
    from services.mcp.tools.notifications import mcp_send_notification
    return await mcp_send_notification(title, message)


# ── Shell ─────────────────────────────────────────────────────────────────────

@mcp.tool()
async def run_shell_command(command: str, timeout_seconds: int = 30) -> dict:
    """
    Execute a shell command and return stdout, stderr, and exit code.
    Use with caution — this has full system access.
    """
    from services.mcp.tools.shell_exec import mcp_run_shell
    return await mcp_run_shell(command, timeout_seconds)


# ── Memory ────────────────────────────────────────────────────────────────────

@mcp.resource("lyra://memory/{memory_type}")
async def get_memory_by_type(memory_type: str) -> str:
    """Access Lyra's memory items of a specific type."""
    from services.mcp.tools.file_ops import mcp_get_memory
    return await mcp_get_memory(memory_type)


def get_mcp_server() -> FastMCP:
    """Return the global FastMCP server instance."""
    return mcp
