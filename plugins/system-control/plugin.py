"""
Lyra Plugin — System Control
Controls volume, screenshots, battery, notifications, and system info on Windows.
"""
from __future__ import annotations

import platform
import subprocess
from datetime import datetime
from pathlib import Path
from typing import Any

from services.plugins.sdk import LyraPlugin


class SystemControlPlugin(LyraPlugin):

    # ── App name → executable mappings ────────────────────────────────────────
    APP_MAP: dict[str, list[str]] = {
        # Communication
        "whatsapp": ["WhatsApp.exe", r"C:\Users\{user}\AppData\Local\WhatsApp\WhatsApp.exe"],
        "telegram": ["Telegram.exe"],
        "discord": ["Discord.exe", r"C:\Users\{user}\AppData\Local\Discord\app-*\Discord.exe"],
        "slack": ["slack.exe"],
        "teams": ["Teams.exe", "ms-teams:"],
        "zoom": ["Zoom.exe"],
        "skype": ["Skype.exe"],
        # Browsers
        "chrome": ["chrome.exe"],
        "firefox": ["firefox.exe"],
        "edge": ["msedge.exe"],
        "brave": ["brave.exe"],
        # System tools
        "notepad": ["notepad.exe"],
        "notepad++": ["notepad++.exe"],
        "calculator": ["calc.exe"],
        "paint": ["mspaint.exe"],
        "wordpad": ["wordpad.exe"],
        "cmd": ["cmd.exe"],
        "powershell": ["powershell.exe"],
        "terminal": ["wt.exe", "cmd.exe"],
        "task manager": ["taskmgr.exe"],
        "control panel": ["control.exe"],
        "settings": ["ms-settings:"],
        "file explorer": ["explorer.exe"],
        "explorer": ["explorer.exe"],
        # Microsoft Office
        "word": ["WINWORD.EXE"],
        "excel": ["EXCEL.EXE"],
        "powerpoint": ["POWERPNT.EXE"],
        "outlook": ["OUTLOOK.EXE"],
        # Media
        "vlc": ["vlc.exe"],
        "spotify": ["Spotify.exe"],
        "photos": ["ms-photos:"],
        "camera": ["microsoft.windows.camera:"],
        # Dev tools
        "vscode": ["Code.exe"],
        "vs code": ["Code.exe"],
        "visual studio code": ["Code.exe"],
        "android studio": ["studio64.exe"],
        "pycharm": ["pycharm64.exe"],
        "git bash": ["git-bash.exe"],
    }

    async def execute_command(self, command: str, args: dict[str, Any]) -> Any:
        handlers = {
            "open_app": self._open_app,
            "get_volume": self._get_volume,
            "set_volume": self._set_volume,
            "mute": self._mute,
            "unmute": self._unmute,
            "take_screenshot": self._take_screenshot,
            "get_battery": self._get_battery,
            "get_system_info": self._get_system_info,
            "send_notification": self._send_notification,
        }
        handler = handlers.get(command)
        if not handler:
            raise ValueError(f"Unknown command: {command}")
        return await handler(args)

    async def _open_app(self, args: dict) -> dict:
        """Open an application by name or executable path."""
        import os
        app_name = args.get("app_name", "").strip().lower()
        if not app_name:
            return {"success": False, "error": "app_name is required"}

        # Try mapped executables first
        candidates = self.APP_MAP.get(app_name, [app_name])

        # Also try the raw name as-is (in case user typed an .exe name)
        if not app_name.endswith(".exe") and app_name not in self.APP_MAP:
            candidates = [app_name + ".exe", app_name]

        last_error = ""
        for exe in candidates:
            try:
                if exe.endswith(":"):
                    # Protocol URI (ms-settings:, ms-photos:, etc.)
                    subprocess.Popen(["start", exe], shell=True)
                    return {"success": True, "launched": exe, "method": "uri"}

                # Expand {user} placeholders
                exe = exe.replace("{user}", os.environ.get("USERNAME", ""))

                # Try to find via where.exe (Windows PATH lookup) first
                where = subprocess.run(
                    ["where", exe], capture_output=True, text=True, timeout=3
                )
                if where.returncode == 0:
                    full_path = where.stdout.strip().splitlines()[0]
                    subprocess.Popen([full_path], shell=False)
                    return {"success": True, "launched": full_path, "method": "path"}

                # Try start command as fallback (searches PATH + app paths)
                result = subprocess.Popen(["start", "", exe], shell=True)
                return {"success": True, "launched": exe, "method": "start"}

            except Exception as exc:
                last_error = str(exc)
                continue

        return {"success": False, "app_name": app_name, "error": f"Could not launch: {last_error}"}

    async def _get_volume(self, args: dict) -> dict:
        if platform.system() == "Windows":
            result = subprocess.run(
                ["powershell", "-Command",
                 "[audio]::Volume * 100 | Write-Host"],
                capture_output=True, text=True, timeout=5
            )
            try:
                vol = int(float(result.stdout.strip()))
                return {"volume": vol, "muted": False}
            except ValueError:
                return {"volume": 50, "muted": False, "note": "Could not detect volume"}
        return {"volume": 50, "muted": False, "platform": platform.system()}

    async def _set_volume(self, args: dict) -> dict:
        level = max(0, min(100, int(args.get("level", 50))))
        if platform.system() == "Windows":
            script = (
                f"$obj = New-Object -ComObject WScript.Shell; "
                f"$vol = {level / 100}; "
                f"(New-Object -ComObject SAPI.SpVoice).Volume = {level}"
            )
            subprocess.run(
                ["powershell", "-Command", script],
                capture_output=True, timeout=5
            )
        if self._context:
            await self._context.emit("system.volume_changed", {"level": level})
        return {"volume_set": level}

    async def _mute(self, args: dict) -> dict:
        if platform.system() == "Windows":
            subprocess.run(
                ["powershell", "-Command",
                 "(New-Object -ComObject WScript.Shell).SendKeys([char]173)"],
                capture_output=True, timeout=5
            )
        return {"muted": True}

    async def _unmute(self, args: dict) -> dict:
        if platform.system() == "Windows":
            subprocess.run(
                ["powershell", "-Command",
                 "(New-Object -ComObject WScript.Shell).SendKeys([char]173)"],
                capture_output=True, timeout=5
            )
        return {"muted": False}

    async def _take_screenshot(self, args: dict) -> dict:
        screenshot_dir = Path(
            args.get("save_path") or self.get_setting("screenshot_dir", "~/Pictures/Lyra")
        ).expanduser()
        screenshot_dir.mkdir(parents=True, exist_ok=True)

        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filepath = screenshot_dir / f"lyra_{timestamp}.png"

        if platform.system() == "Windows":
            subprocess.run(
                ["powershell", "-Command",
                 f"Add-Type -AssemblyName System.Windows.Forms; "
                 f"[System.Windows.Forms.Screen]::PrimaryScreen | "
                 f"ForEach-Object {{ $bmp = New-Object System.Drawing.Bitmap($_.Bounds.Width, $_.Bounds.Height); "
                 f"$g = [System.Drawing.Graphics]::FromImage($bmp); "
                 f"$g.CopyFromScreen($_.Bounds.Location, [System.Drawing.Point]::Empty, $_.Bounds.Size); "
                 f"$bmp.Save('{filepath}') }}"],
                timeout=10
            )

        if self._context:
            await self._context.emit("system.screenshot_taken", {"path": str(filepath)})
        return {"path": str(filepath), "timestamp": timestamp}

    async def _get_battery(self, args: dict) -> dict:
        try:
            import psutil
            battery = psutil.sensors_battery()
            if battery:
                return {
                    "percent": battery.percent,
                    "plugged": battery.power_plugged,
                    "time_left_minutes": int(battery.secsleft / 60) if battery.secsleft > 0 else None,
                }
        except ImportError:
            pass
        return {"percent": None, "plugged": None, "note": "psutil not available"}

    async def _get_system_info(self, args: dict) -> dict:
        info: dict[str, Any] = {"platform": platform.system(), "processor": platform.processor()}
        try:
            import psutil
            info["cpu_percent"] = psutil.cpu_percent(interval=0.5)
            mem = psutil.virtual_memory()
            info["ram_total_gb"] = round(mem.total / (1024 ** 3), 1)
            info["ram_used_gb"] = round(mem.used / (1024 ** 3), 1)
            info["ram_percent"] = mem.percent
            disk = psutil.disk_usage("/")
            info["disk_total_gb"] = round(disk.total / (1024 ** 3), 1)
            info["disk_used_gb"] = round(disk.used / (1024 ** 3), 1)
            info["disk_percent"] = disk.percent
        except ImportError:
            info["note"] = "psutil not available for detailed metrics"
        return info

    async def _send_notification(self, args: dict) -> dict:
        title = args.get("title", "Lyra")
        message = args.get("message", "")
        if platform.system() == "Windows":
            script = (
                f"[Windows.UI.Notifications.ToastNotificationManager, "
                f"Windows.UI.Notifications, ContentType = WindowsRuntime] | Out-Null; "
                f"$template = [Windows.UI.Notifications.ToastTemplateType]::ToastText02; "
                f"$xml = [Windows.UI.Notifications.ToastNotificationManager]::GetTemplateContent($template); "
                f"$xml.GetElementsByTagName('text')[0].AppendChild($xml.CreateTextNode('{title}')); "
                f"$xml.GetElementsByTagName('text')[1].AppendChild($xml.CreateTextNode('{message}')); "
                f"$toast = [Windows.UI.Notifications.ToastNotification]::new($xml); "
                f"[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier('Lyra').Show($toast)"
            )
            subprocess.run(
                ["powershell", "-Command", script],
                capture_output=True, timeout=5
            )
        return {"sent": True, "title": title, "message": message}
