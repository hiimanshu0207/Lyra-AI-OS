"""MCP tools — desktop notifications."""
from __future__ import annotations
import platform
import subprocess


async def mcp_send_notification(title: str, message: str) -> str:
    if platform.system() == "Windows":
        script = (
            f"Add-Type -AssemblyName System.Windows.Forms; "
            f"$notify = New-Object System.Windows.Forms.NotifyIcon; "
            f"$notify.Icon = [System.Drawing.SystemIcons]::Information; "
            f"$notify.Visible = $true; "
            f"$notify.ShowBalloonTip(5000, '{title}', '{message}', "
            f"[System.Windows.Forms.ToolTipIcon]::Info)"
        )
        subprocess.run(["powershell", "-Command", script], capture_output=True, timeout=10)
    return f"Notification sent: {title}"
