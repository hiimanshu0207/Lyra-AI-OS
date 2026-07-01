"""
Lyra AI OS — Plugin Event Bus
Dedicated publish/subscribe bus for plugin ↔ core ↔ plugin communication.
"""
from __future__ import annotations

import asyncio
from collections import defaultdict
from typing import Any, Callable, Coroutine

from core.logging import get_logger

logger = get_logger(__name__)

Handler = Callable[..., Coroutine[Any, Any, None]]


class PluginEventBus:
    """
    Event bus scoped to the plugin system.
    Plugins publish events here; the core and other plugins can subscribe.
    """

    def __init__(self) -> None:
        self._handlers: dict[str, list[Handler]] = defaultdict(list)

    def subscribe(self, event_name: str, handler: Handler) -> None:
        self._handlers[event_name].append(handler)

    def unsubscribe(self, event_name: str, handler: Handler) -> None:
        handlers = self._handlers.get(event_name, [])
        if handler in handlers:
            handlers.remove(handler)

    async def publish(
        self, event_name: str, plugin_id: str, data: dict[str, Any]
    ) -> None:
        handlers = list(self._handlers.get(event_name, []))
        if not handlers:
            return

        event_payload = {
            "event": event_name,
            "source_plugin": plugin_id,
            "data": data,
        }

        tasks = [
            asyncio.create_task(self._safe_call(h, event_payload))
            for h in handlers
        ]
        await asyncio.gather(*tasks, return_exceptions=True)

    async def _safe_call(self, handler: Handler, payload: dict[str, Any]) -> None:
        try:
            await handler(payload)
        except Exception as exc:
            logger.error(
                "plugin_event_handler_error",
                handler=handler.__name__,
                error=str(exc),
            )

    def clear_plugin_handlers(self, plugin_id: str) -> None:
        """Remove all handlers registered by a specific plugin (on unload)."""
        # Handlers must be tagged with plugin_id attr to support this
        for event_name, handlers in self._handlers.items():
            self._handlers[event_name] = [
                h for h in handlers
                if getattr(h, "_plugin_id", None) != plugin_id
            ]
