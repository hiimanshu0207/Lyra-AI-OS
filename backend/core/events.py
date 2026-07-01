"""
Lyra AI OS — Async Event Bus
Decoupled publish/subscribe event system for inter-service communication.
Supports typed events, priority listeners, and async handlers.
"""
from __future__ import annotations

import asyncio
from collections import defaultdict
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable, Coroutine, TypeVar
from uuid import uuid4

from core.logging import get_logger

logger = get_logger(__name__)

HandlerFunc = Callable[..., Coroutine[Any, Any, None]]


class EventPriority(int, Enum):
    LOW = 0
    NORMAL = 50
    HIGH = 100
    CRITICAL = 200


@dataclass
class Event:
    """Base event class. All events should subclass this."""
    event_id: str = field(default_factory=lambda: str(uuid4()))
    source: str = "system"

    @property
    def event_type(self) -> str:
        return self.__class__.__name__


@dataclass
class Subscription:
    """Internal subscription record."""
    subscription_id: str
    event_type: str
    handler: HandlerFunc
    priority: EventPriority
    once: bool  # Auto-unsubscribe after first fire


# ── Concrete Events ───────────────────────────────────────────────────────────

@dataclass
class ConversationCreatedEvent(Event):
    conversation_id: str = ""
    title: str = ""


@dataclass
class MessageReceivedEvent(Event):
    conversation_id: str = ""
    message_id: str = ""
    role: str = ""
    content: str = ""


@dataclass
class AIResponseStreamingEvent(Event):
    conversation_id: str = ""
    message_id: str = ""
    token: str = ""
    is_final: bool = False


@dataclass
class AIProviderChangedEvent(Event):
    old_provider: str = ""
    new_provider: str = ""
    reason: str = ""


@dataclass
class MemoryItemAddedEvent(Event):
    memory_id: str = ""
    memory_type: str = ""
    content: str = ""


@dataclass
class PluginLoadedEvent(Event):
    plugin_id: str = ""
    plugin_name: str = ""
    version: str = ""


@dataclass
class PluginUnloadedEvent(Event):
    plugin_id: str = ""
    reason: str = ""


@dataclass
class PluginCommandInvokedEvent(Event):
    plugin_id: str = ""
    command: str = ""
    args: dict[str, Any] = field(default_factory=dict)


@dataclass
class DevicePairedEvent(Event):
    device_id: str = ""
    device_name: str = ""
    transport: str = ""


@dataclass
class SyncItemEvent(Event):
    item_type: str = ""
    item_id: str = ""
    operation: str = ""
    device_id: str = ""


@dataclass
class ClipboardChangedEvent(Event):
    content: str = ""
    content_type: str = "text"
    device_id: str = ""


@dataclass
class SystemNotificationEvent(Event):
    title: str = ""
    body: str = ""
    icon: str = ""
    action_url: str = ""


@dataclass
class AuditEvent(Event):
    action: str = ""
    resource: str = ""
    resource_id: str = ""
    actor: str = "user"
    outcome: str = "success"
    metadata: dict[str, Any] = field(default_factory=dict)


# ── Event Bus ─────────────────────────────────────────────────────────────────

class EventBus:
    """
    Async publish/subscribe event bus.
    Handlers are called in priority order (highest first).
    All handlers are called concurrently within the same priority level.
    """

    def __init__(self) -> None:
        # event_type → sorted list of Subscription
        self._subscriptions: dict[str, list[Subscription]] = defaultdict(list)
        self._wildcard_subscriptions: list[Subscription] = []
        self._lock = asyncio.Lock()

    def subscribe(
        self,
        event_type: type[Event] | str,
        handler: HandlerFunc,
        priority: EventPriority = EventPriority.NORMAL,
        once: bool = False,
    ) -> str:
        """
        Subscribe to an event type.
        Returns a subscription ID for later unsubscription.
        """
        type_name = event_type.__name__ if isinstance(event_type, type) else event_type
        sub_id = str(uuid4())
        subscription = Subscription(
            subscription_id=sub_id,
            event_type=type_name,
            handler=handler,
            priority=priority,
            once=once,
        )

        subs = self._subscriptions[type_name]
        # Insert sorted by priority descending
        insert_idx = next(
            (i for i, s in enumerate(subs) if s.priority < priority),
            len(subs),
        )
        subs.insert(insert_idx, subscription)

        logger.debug(
            "event_subscribed",
            event_type=type_name,
            handler=handler.__name__,
            priority=priority.name,
        )
        return sub_id

    def subscribe_all(
        self,
        handler: HandlerFunc,
        priority: EventPriority = EventPriority.NORMAL,
    ) -> str:
        """Subscribe to all events (wildcard)."""
        sub_id = str(uuid4())
        subscription = Subscription(
            subscription_id=sub_id,
            event_type="*",
            handler=handler,
            priority=priority,
            once=False,
        )
        self._wildcard_subscriptions.append(subscription)
        return sub_id

    async def unsubscribe(self, subscription_id: str) -> bool:
        """Remove a subscription by ID. Returns True if found."""
        async with self._lock:
            for subs in self._subscriptions.values():
                for i, sub in enumerate(subs):
                    if sub.subscription_id == subscription_id:
                        subs.pop(i)
                        return True
            for i, sub in enumerate(self._wildcard_subscriptions):
                if sub.subscription_id == subscription_id:
                    self._wildcard_subscriptions.pop(i)
                    return True
        return False

    async def publish(self, event: Event) -> int:
        """
        Publish an event to all subscribers.
        Returns the number of handlers invoked.
        """
        event_type = event.event_type
        subs = list(self._subscriptions.get(event_type, []))
        wildcards = list(self._wildcard_subscriptions)

        all_subs = sorted(
            subs + wildcards,
            key=lambda s: s.priority,
            reverse=True,
        )

        if not all_subs:
            logger.debug("event_no_subscribers", event_type=event_type)
            return 0

        logger.debug(
            "event_published",
            event_type=event_type,
            event_id=event.event_id,
            subscriber_count=len(all_subs),
        )

        one_shot_ids: list[str] = []
        tasks: list[asyncio.Task] = []

        for sub in all_subs:
            task = asyncio.create_task(
                self._invoke_handler(sub, event),
                name=f"event_{event_type}_{sub.subscription_id[:8]}",
            )
            tasks.append(task)
            if sub.once:
                one_shot_ids.append(sub.subscription_id)

        await asyncio.gather(*tasks, return_exceptions=True)

        # Remove one-shot subscriptions
        for sub_id in one_shot_ids:
            await self.unsubscribe(sub_id)

        return len(tasks)

    async def _invoke_handler(self, sub: Subscription, event: Event) -> None:
        """Safely invoke a handler, catching and logging any exceptions."""
        try:
            await sub.handler(event)
        except Exception as exc:
            logger.error(
                "event_handler_error",
                event_type=event.event_type,
                handler=sub.handler.__name__,
                error=str(exc),
                exc_info=exc,
            )

    def clear(self) -> None:
        """Remove all subscriptions. Primarily used in tests."""
        self._subscriptions.clear()
        self._wildcard_subscriptions.clear()


# ── Global Event Bus Singleton ────────────────────────────────────────────────

_event_bus: EventBus | None = None


def get_event_bus() -> EventBus:
    """Return the global event bus singleton."""
    global _event_bus
    if _event_bus is None:
        _event_bus = EventBus()
    return _event_bus
