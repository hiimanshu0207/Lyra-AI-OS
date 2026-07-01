"""
Lyra AI OS — Ollama Local AI Provider
Connects to a local Ollama instance for fully offline AI inference.
Automatically detects available models and handles connection failures gracefully.
"""
from __future__ import annotations

import asyncio
import time
from collections.abc import AsyncGenerator
from typing import Any

import httpx
import ollama as ollama_lib
from ollama import AsyncClient

from config import get_settings
from core.exceptions import AIProviderUnavailableError
from core.logging import get_logger
from services.ai.base import (
    AIMessage,
    AIProvider,
    AIResponse,
    AIStreamChunk,
    MessageRole,
    ProviderHealth,
)

logger = get_logger(__name__)


class OllamaProvider(AIProvider):
    """
    Local Ollama provider for fully offline AI inference.
    Always 'configured' — just requires Ollama service to be running.
    """

    def __init__(self) -> None:
        self._settings = get_settings()
        self._client = AsyncClient(host=self._settings.ollama_base_url)
        self._available_models: list[str] = []
        self._last_model_refresh: float = 0.0
        logger.info(
            "ollama_initialized",
            base_url=self._settings.ollama_base_url,
            model=self.default_model,
        )

    @property
    def name(self) -> str:
        return "ollama"

    @property
    def default_model(self) -> str:
        return self._settings.ollama_model

    @property
    def is_configured(self) -> bool:
        # Ollama is always "configured" — no API key needed
        return True

    async def _is_running(self) -> bool:
        """Check if Ollama service is reachable."""
        try:
            async with httpx.AsyncClient(timeout=2.0) as client:
                resp = await client.get(self._settings.ollama_base_url)
                return resp.status_code == 200
        except (httpx.ConnectError, httpx.TimeoutException):
            return False

    async def _refresh_models(self) -> None:
        """Refresh the list of locally available models (cached for 60s)."""
        now = time.time()
        if now - self._last_model_refresh < 60.0:
            return
        try:
            response = await self._client.list()
            self._available_models = [m.model for m in response.models if m.model]
            self._last_model_refresh = now
            logger.debug("ollama_models_refreshed", count=len(self._available_models))
        except Exception as exc:
            logger.warning("ollama_model_refresh_failed", error=str(exc))

    def list_models(self) -> list[str]:
        return self._available_models or [self._settings.ollama_model]

    def _convert_messages(
        self, messages: list[AIMessage], system_prompt: str | None
    ) -> list[dict[str, str]]:
        result: list[dict[str, str]] = []
        if system_prompt:
            result.append({"role": "system", "content": system_prompt})
        for msg in messages:
            role = "assistant" if msg.role == MessageRole.ASSISTANT else (
                "system" if msg.role == MessageRole.SYSTEM else "user"
            )
            result.append({"role": role, "content": msg.content})
        return result

    async def stream_chat(
        self,
        messages: list[AIMessage],
        model: str | None = None,
        system_prompt: str | None = None,
        temperature: float | None = None,
        max_tokens: int | None = None,
        tools: list[dict[str, Any]] | None = None,
    ) -> AsyncGenerator[AIStreamChunk, None]:
        if not await self._is_running():
            raise AIProviderUnavailableError(
                self.name,
                f"Ollama service is not running at {self._settings.ollama_base_url}",
            )

        await self._refresh_models()
        selected_model = model or self.default_model
        ollama_messages = self._convert_messages(messages, system_prompt)

        options: dict[str, Any] = {}
        if temperature is not None:
            options["temperature"] = temperature
        if max_tokens:
            options["num_predict"] = max_tokens

        try:
            stream = await self._client.chat(
                model=selected_model,
                messages=ollama_messages,
                stream=True,
                options=options if options else None,
            )

            prompt_tokens = 0
            completion_tokens = 0

            async for chunk in stream:
                if chunk.message and chunk.message.content:
                    yield AIStreamChunk(content=chunk.message.content)

                if chunk.done:
                    prompt_tokens = getattr(chunk, "prompt_eval_count", 0) or 0
                    completion_tokens = getattr(chunk, "eval_count", 0) or 0
                    yield AIStreamChunk(
                        is_final=True,
                        finish_reason="stop",
                        usage={
                            "prompt_tokens": prompt_tokens,
                            "completion_tokens": completion_tokens,
                            "total_tokens": prompt_tokens + completion_tokens,
                        },
                    )

        except ollama_lib.ResponseError as exc:
            raise AIProviderUnavailableError(self.name, str(exc)) from exc
        except Exception as exc:
            raise AIProviderUnavailableError(self.name, str(exc)) from exc

    async def complete(
        self,
        messages: list[AIMessage],
        model: str | None = None,
        system_prompt: str | None = None,
        temperature: float | None = None,
        max_tokens: int | None = None,
        tools: list[dict[str, Any]] | None = None,
    ) -> AIResponse:
        if not await self._is_running():
            raise AIProviderUnavailableError(
                self.name,
                f"Ollama service is not running at {self._settings.ollama_base_url}",
            )

        selected_model = model or self.default_model
        ollama_messages = self._convert_messages(messages, system_prompt)
        options: dict[str, Any] = {}
        if temperature is not None:
            options["temperature"] = temperature
        if max_tokens:
            options["num_predict"] = max_tokens

        start = time.perf_counter()
        try:
            response = await self._client.chat(
                model=selected_model,
                messages=ollama_messages,
                stream=False,
                options=options if options else None,
            )
            latency_ms = (time.perf_counter() - start) * 1000
            prompt_tokens = getattr(response, "prompt_eval_count", 0) or 0
            completion_tokens = getattr(response, "eval_count", 0) or 0

            return AIResponse(
                content=response.message.content or "",
                provider=self.name,
                model=selected_model,
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
                total_tokens=prompt_tokens + completion_tokens,
                latency_ms=latency_ms,
                raw_response=response,
            )
        except ollama_lib.ResponseError as exc:
            raise AIProviderUnavailableError(self.name, str(exc)) from exc

    async def health_check(self) -> ProviderHealth:
        start = time.perf_counter()
        running = await self._is_running()
        latency_ms = (time.perf_counter() - start) * 1000

        if not running:
            return ProviderHealth(
                provider_name=self.name,
                is_available=False,
                is_configured=True,
                error="Ollama service is not running",
                models=self.list_models(),
            )

        await self._refresh_models()
        return ProviderHealth(
            provider_name=self.name,
            is_available=True,
            is_configured=True,
            latency_ms=latency_ms,
            models=self.list_models(),
        )
