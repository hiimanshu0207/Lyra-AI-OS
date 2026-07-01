"""
Lyra Plugin — Calendar
Manages local calendar events stored as JSON. Supports listing, creating,
deleting, and searching events. Google Calendar and CalDav integration
is available via plugin settings.
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any
from uuid import uuid4

from services.plugins.sdk import LyraPlugin


class CalendarPlugin(LyraPlugin):

    async def on_load(self) -> None:
        await super().on_load()
        self._data_file = self._plugin_dir / "events.json"
        self._events: list[dict[str, Any]] = []
        if self._data_file.exists():
            try:
                self._events = json.loads(self._data_file.read_text())
            except json.JSONDecodeError:
                self._events = []

    async def on_unload(self) -> None:
        self._save()
        await super().on_unload()

    def _save(self) -> None:
        self._data_file.write_text(json.dumps(self._events, indent=2))

    async def execute_command(self, command: str, args: dict[str, Any]) -> Any:
        handlers = {
            "list_events": self._list_events,
            "create_event": self._create_event,
            "delete_event": self._delete_event,
            "search_events": self._search_events,
        }
        h = handlers.get(command)
        if not h:
            raise ValueError(f"Unknown command: {command}")
        return await h(args)

    async def _list_events(self, args: dict) -> list[dict]:
        days_ahead = int(args.get("days_ahead", 7))
        now = datetime.now()
        cutoff = now + timedelta(days=days_ahead)
        upcoming = []
        for event in self._events:
            try:
                start = datetime.fromisoformat(event["start"])
                if now <= start <= cutoff:
                    upcoming.append(event)
            except (KeyError, ValueError):
                continue
        return sorted(upcoming, key=lambda e: e.get("start", ""))

    async def _create_event(self, args: dict) -> dict:
        event_id = str(uuid4())
        event = {
            "id": event_id,
            "title": args.get("title", "Untitled"),
            "start": args.get("start", datetime.now().isoformat()),
            "end": args.get("end", (datetime.now() + timedelta(hours=1)).isoformat()),
            "description": args.get("description", ""),
            "created_at": datetime.now().isoformat(),
        }
        self._events.append(event)
        self._save()
        if self._context:
            await self._context.emit("calendar.event_created", {"event_id": event_id, "title": event["title"]})
        return event

    async def _delete_event(self, args: dict) -> dict:
        event_id = args.get("event_id", "")
        original_count = len(self._events)
        self._events = [e for e in self._events if e.get("id") != event_id]
        self._save()
        deleted = original_count > len(self._events)
        if deleted and self._context:
            await self._context.emit("calendar.event_deleted", {"event_id": event_id})
        return {"deleted": deleted, "event_id": event_id}

    async def _search_events(self, args: dict) -> list[dict]:
        query = args.get("query", "").lower()
        if not query:
            return self._events[:50]
        return [
            e for e in self._events
            if query in e.get("title", "").lower()
            or query in e.get("description", "").lower()
        ][:50]
