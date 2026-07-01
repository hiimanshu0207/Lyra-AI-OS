"""
Lyra AI OS — Intelligent AI Provider Router
Manages all providers with priority-based routing, health tracking, latency monitoring,
hot-switching mid-conversation, and automatic failover.
"""
from __future__ import annotations

import asyncio
import time
from collections.abc import AsyncGenerator
from typing import Any

from config import AIProviderName, get_settings
from core.events import AIProviderChangedEvent, get_event_bus
from core.exceptions import NoAvailableProviderError
from core.logging import get_logger
from services.ai.base import (
    AIMessage,
    AIProvider,
    AIResponse,
    AIStreamChunk,
    ProviderHealth,
)
from services.ai.claude import ClaudeProvider
from services.ai.gemini import GeminiProvider
from services.ai.ollama import OllamaProvider
from services.ai.openai_provider import OpenAIProvider

logger = get_logger(__name__)

HEALTH_CHECK_INTERVAL = 30.0
LATENCY_WINDOW = 10


class ProviderRouter:
    """
    Smart AI provider router with:
    - User-override → configured priority order → Ollama fallback
    - Per-provider health tracking with periodic background checks
    - Latency moving average for cost-aware routing
    - Hot-switching: preserve conversation context across provider changes
    - Automatic failover on error
    """

    def __init__(self) -> None:
        self._settings = get_settings()
        self._event_bus = get_event_bus()

        self._providers: dict[str, AIProvider] = {
            AIProviderName.GEMINI: GeminiProvider(),
            AIProviderName.CLAUDE: ClaudeProvider(),
            AIProviderName.OPENAI: OpenAIProvider(),
            AIProviderName.OLLAMA: OllamaProvider(),
        }

        self._health: dict[str, ProviderHealth] = {}
        self._latencies: dict[str, list[float]] = {name: [] for name in self._providers}
        self._conversation_providers: dict[str, str] = {}
        self._active_provider: str = self._settings.default_provider.value
        self._health_check_task: asyncio.Task | None = None

    async def start(self) -> None:
        """Start background health checking."""
        await self._check_all_health()
        self._health_check_task = asyncio.create_task(
            self._health_check_loop(), name="provider_health_check"
        )
        logger.info("provider_router_started", active=self._active_provider)

    async def stop(self) -> None:
        if self._health_check_task:
            self._health_check_task.cancel()
            try:
                await self._health_check_task
            except asyncio.CancelledError:
                pass

    async def _health_check_loop(self) -> None:
        while True:
            await asyncio.sleep(HEALTH_CHECK_INTERVAL)
            await self._check_all_health()

    async def _check_all_health(self) -> None:
        tasks = [provider.health_check() for provider in self._providers.values()]
        results = await asyncio.gather(*tasks, return_exceptions=True)
        for provider_name, result in zip(self._providers.keys(), results):
            if isinstance(result, ProviderHealth):
                self._health[provider_name] = result
                if result.latency_ms:
                    self._record_latency(provider_name, result.latency_ms)
            else:
                self._health[provider_name] = ProviderHealth(
                    provider_name=provider_name,
                    is_available=False,
                    is_configured=False,
                    error=str(result),
                )
        logger.debug(
            "health_check_complete",
            available=[n for n, h in self._health.items() if h.is_available],
        )

    def _record_latency(self, provider_name: str, latency_ms: float) -> None:
        window = self._latencies[provider_name]
        window.append(latency_ms)
        if len(window) > LATENCY_WINDOW:
            window.pop(0)

    def _avg_latency(self, provider_name: str) -> float:
        window = self._latencies[provider_name]
        return sum(window) / len(window) if window else float("inf")

    def _get_priority_order(
        self, user_override: str | None = None, conversation_id: str | None = None
    ) -> list[str]:
        if user_override:
            rest = [
                p.value for p in self._settings.provider_priority
                if p.value != user_override
            ]
            return [user_override] + rest

        if conversation_id and conversation_id in self._conversation_providers:
            preferred = self._conversation_providers[conversation_id]
            rest = [
                p.value for p in self._settings.provider_priority
                if p.value != preferred
            ]
            return [preferred] + rest

        return [p.value for p in self._settings.provider_priority]

    def _is_available(self, provider_name: str) -> bool:
        health = self._health.get(provider_name)
        if health is None:
            return self._providers[provider_name].is_configured
        return health.is_available

    async def switch_provider(
        self,
        provider_name: str,
        conversation_id: str | None = None,
    ) -> ProviderHealth:
        if provider_name not in self._providers:
            raise ValueError(f"Unknown provider: {provider_name}")

        old = self._active_provider if not conversation_id else (
            self._conversation_providers.get(conversation_id, self._active_provider)
        )

        if conversation_id:
            self._conversation_providers[conversation_id] = provider_name
        else:
            self._active_provider = provider_name

        health = await self._providers[provider_name].health_check()
        self._health[provider_name] = health

        await self._event_bus.publish(AIProviderChangedEvent(
            old_provider=old,
            new_provider=provider_name,
            reason="user_request",
        ))

        logger.info(
            "provider_switched",
            old=old,
            new=provider_name,
            conversation_id=conversation_id,
            available=health.is_available,
        )
        return health

    async def stream_chat(
        self,
        messages: list[AIMessage],
        provider_override: str | None = None,
        model: str | None = None,
        system_prompt: str | None = None,
        temperature: float | None = None,
        max_tokens: int | None = None,
        tools: list[dict[str, Any]] | None = None,
        conversation_id: str | None = None,
    ) -> AsyncGenerator[AIStreamChunk, None]:
        """
        Stream a chat response through the best available provider.
        Automatically fails over to the next provider on error.
        Returns an async generator — iterate with `async for chunk in router.stream_chat(...)`.
        """
        priority = self._get_priority_order(provider_override, conversation_id)
        last_error: Exception | None = None

        for provider_name in priority:
            if not self._is_available(provider_name):
                logger.debug("provider_skipped_unavailable", provider=provider_name)
                continue

            provider = self._providers[provider_name]
            logger.info(
                "streaming_via_provider",
                provider=provider_name,
                model=model or provider.default_model,
            )
            start = time.perf_counter()

            try:
                # Collect into a list first to detect connection errors early
                gen = provider.stream_chat(
                    messages=messages,
                    model=model,
                    system_prompt=system_prompt,
                    temperature=temperature,
                    max_tokens=max_tokens,
                    tools=tools,
                )
                # Yield from the provider's generator directly
                async for chunk in gen:
                    yield chunk

                latency_ms = (time.perf_counter() - start) * 1000
                self._record_latency(provider_name, latency_ms)
                return  # Success

            except Exception as exc:
                last_error = exc
                latency_ms = (time.perf_counter() - start) * 1000
                logger.warning(
                    "provider_stream_failed",
                    provider=provider_name,
                    error=str(exc),
                    latency_ms=latency_ms,
                )
                if provider_name in self._health:
                    self._health[provider_name].is_available = False
                continue

        raise NoAvailableProviderError() from last_error

    async def complete(
        self,
        messages: list[AIMessage],
        provider_override: str | None = None,
        model: str | None = None,
        system_prompt: str | None = None,
        temperature: float | None = None,
        max_tokens: int | None = None,
        tools: list[dict[str, Any]] | None = None,
        conversation_id: str | None = None,
    ) -> AIResponse:
        """Complete (non-streaming) with automatic failover."""
        priority = self._get_priority_order(provider_override, conversation_id)
        last_error: Exception | None = None

        for provider_name in priority:
            if not self._is_available(provider_name):
                continue

            provider = self._providers[provider_name]
            try:
                response = await provider.complete(
                    messages=messages,
                    model=model,
                    system_prompt=system_prompt,
                    temperature=temperature,
                    max_tokens=max_tokens,
                    tools=tools,
                )
                self._record_latency(provider_name, response.latency_ms)
                return response
            except Exception as exc:
                last_error = exc
                if provider_name in self._health:
                    self._health[provider_name].is_available = False
                continue

        raise NoAvailableProviderError() from last_error

    def get_all_health(self) -> dict[str, ProviderHealth]:
        return dict(self._health)

    def get_active_provider(self, conversation_id: str | None = None) -> str:
        if conversation_id and conversation_id in self._conversation_providers:
            return self._conversation_providers[conversation_id]
        return self._active_provider

    def get_provider(self, name: str) -> AIProvider | None:
        return self._providers.get(name)
