"""
Lyra Plugin — File Manager
Provides file system operations: list, read, write, delete, search.
"""
from __future__ import annotations

import fnmatch
import os
import stat
from datetime import datetime
from pathlib import Path
from typing import Any

from services.plugins.sdk import LyraPlugin


class FileManagerPlugin(LyraPlugin):

    async def on_load(self) -> None:
        await super().on_load()
        self._max_bytes = int(self.get_setting("max_file_size_mb", 10)) * 1024 * 1024

    def _check_allowed(self, path: str) -> Path:
        """Validate path is within allowed directories."""
        resolved = Path(path).resolve()
        allowed = self.get_setting("allowed_directories", [])
        if allowed:
            if not any(
                str(resolved).startswith(str(Path(a).resolve()))
                for a in allowed
            ):
                raise PermissionError(
                    f"Path '{resolved}' is outside allowed directories"
                )
        return resolved

    async def execute_command(self, command: str, args: dict[str, Any]) -> Any:
        if command == "list_directory":
            return await self._list_directory(args["path"])
        elif command == "read_file":
            return await self._read_file(args["path"])
        elif command == "write_file":
            return await self._write_file(args["path"], args["content"])
        elif command == "delete_file":
            return await self._delete_file(args["path"])
        elif command == "get_file_info":
            return await self._get_file_info(args["path"])
        elif command == "search_files":
            return await self._search_files(args["directory"], args.get("pattern", "*"))
        else:
            raise ValueError(f"Unknown command: {command}")

    async def _list_directory(self, path: str) -> list[dict[str, Any]]:
        resolved = self._check_allowed(path)
        if not resolved.exists():
            raise FileNotFoundError(f"Directory not found: {path}")
        if not resolved.is_dir():
            raise NotADirectoryError(f"Not a directory: {path}")

        entries = []
        for entry in sorted(resolved.iterdir()):
            stat_info = entry.stat()
            entries.append({
                "name": entry.name,
                "path": str(entry),
                "is_dir": entry.is_dir(),
                "size": stat_info.st_size if not entry.is_dir() else 0,
                "modified": datetime.fromtimestamp(stat_info.st_mtime).isoformat(),
                "extension": entry.suffix.lower() if entry.is_file() else "",
            })
        return entries

    async def _read_file(self, path: str) -> dict[str, Any]:
        resolved = self._check_allowed(path)
        if not resolved.exists():
            raise FileNotFoundError(f"File not found: {path}")
        if resolved.stat().st_size > self._max_bytes:
            raise ValueError(
                f"File too large: {resolved.stat().st_size} bytes "
                f"(max {self._max_bytes})"
            )
        content = resolved.read_text(encoding="utf-8", errors="replace")
        return {"path": str(resolved), "content": content, "size": len(content)}

    async def _write_file(self, path: str, content: str) -> dict[str, Any]:
        resolved = self._check_allowed(path)
        resolved.parent.mkdir(parents=True, exist_ok=True)
        resolved.write_text(content, encoding="utf-8")
        if self._context:
            await self._context.emit("file.created", {"path": str(resolved)})
        return {"path": str(resolved), "bytes_written": len(content.encode())}

    async def _delete_file(self, path: str) -> dict[str, Any]:
        resolved = self._check_allowed(path)
        if not resolved.exists():
            raise FileNotFoundError(f"File not found: {path}")
        resolved.unlink()
        if self._context:
            await self._context.emit("file.deleted", {"path": str(resolved)})
        return {"deleted": str(resolved)}

    async def _get_file_info(self, path: str) -> dict[str, Any]:
        resolved = self._check_allowed(path)
        if not resolved.exists():
            raise FileNotFoundError(f"Path not found: {path}")
        s = resolved.stat()
        return {
            "path": str(resolved),
            "name": resolved.name,
            "extension": resolved.suffix.lower(),
            "is_dir": resolved.is_dir(),
            "size": s.st_size,
            "created": datetime.fromtimestamp(s.st_ctime).isoformat(),
            "modified": datetime.fromtimestamp(s.st_mtime).isoformat(),
            "readable": os.access(resolved, os.R_OK),
            "writable": os.access(resolved, os.W_OK),
        }

    async def _search_files(self, directory: str, pattern: str) -> list[dict[str, Any]]:
        resolved = self._check_allowed(directory)
        if not resolved.is_dir():
            raise NotADirectoryError(f"Not a directory: {directory}")
        results = []
        for root, dirs, files in os.walk(resolved):
            # Skip hidden directories
            dirs[:] = [d for d in dirs if not d.startswith(".")]
            for filename in files:
                if fnmatch.fnmatch(filename.lower(), pattern.lower()):
                    filepath = Path(root) / filename
                    results.append({
                        "name": filename,
                        "path": str(filepath),
                        "size": filepath.stat().st_size,
                    })
            if len(results) >= 500:
                break
        return results
