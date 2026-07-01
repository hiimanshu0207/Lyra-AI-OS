"""
Lyra AI OS — OpenAI Provider
Implements GPT-4o / GPT-4o-mini with streaming via the openai SDK.
"""
from __future__ import annotations

import time
from collections.abc import AsyncGenerator
from typing import Any

from openai import AsyncOpenAI, AuthenticationError, RateLimitError, APIError

from config import get_settings
from core.exceptions import AIProviderAuthError, AIProviderUnavailableError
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


class OpenAIProvider(AIProvider):
    """OpenAI GPT-4o / GPT-4o-mini provider."""

    def __init__(self) -> None:
        self._settings = get_settings()
        self._client: AsyncOpenAI | None = None
        self._configured = False
        self._initialize()

    def _initialize(self) -> None:
        api_key = self._settings.openai_api_key
        if not api_key:
            logger.warning("openai_not_configured", reason="OPENAI_API_KEY not set")
            return
        try:
            self._client = AsyncOpenAI(
                api_key=api_key,
                base_url=self._settings.openai_base_url,
            )
            self._configured = True
            logger.info("openai_initialized", model=self.default_model)
        except Exception as exc:
            logger.error("openai_init_failed", error=str(exc))

    @property
    def name(self) -> str:
        return "openai"

    @property
    def default_model(self) -> str:
        return self._settings.openai_model_mini

    @property
    def is_configured(self) -> bool:
        return self._configured

    def list_models(self) -> list[str]:
        return [
            self._settings.openai_model_mini,
            self._settings.openai_model_full,
            "gpt-4-turbo",
            "o1-mini",
            "o1-preview",
        ]

    def _convert_messages(
        self, messages: list[AIMessage], system_prompt: str | None
    ) -> list[dict[str, str]]:
        """Convert to OpenAI message format, prepending system prompt if provided."""
        result: list[dict[str, str]] = []
        if system_prompt:
            result.append({"role": "system", "content": system_prompt})

        for msg in messages:
            if msg.role == MessageRole.SYSTEM:
                result.append({"role": "system", "content": msg.content})
            elif msg.role == MessageRole.ASSISTANT:
                result.append({"role": "assistant", "content": msg.content})
            elif msg.role == MessageRole.TOOL:
                result.append({"role": "tool", "content": msg.content, "name": msg.name or ""})
            else:
                result.append({"role": "user", "content": msg.content})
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
        if not self._configured or not self._client:
            raise AIProviderAuthError(self.name)

        oai_messages = self._convert_messages(messages, system_prompt)
        kwargs: dict[str, Any] = {
            "model": model or self.default_model,
            "messages": oai_messages,
            "stream": True,
            "stream_options": {"include_usage": True},
        }
        if temperature is not None:
            kwargs["temperature"] = temperature
        if max_tokens:
            kwargs["max_tokens"] = max_tokens
        if tools:
            kwargs["tools"] = tools

        try:
            stream = await self._client.chat.completions.create(**kwargs)
            prompt_tokens = 0
            completion_tokens = 0

            async for chunk in stream:
                delta = chunk.choices[0].delta if chunk.choices else None
                if delta and delta.content:
                    yield AIStreamChunk(content=delta.content)

                # Usage comes in the final chunk when stream_options is set
                if chunk.usage:
                    prompt_tokens = chunk.usage.prompt_tokens
                    completion_tokens = chunk.usage.completion_tokens

                finish = chunk.choices[0].finish_reason if chunk.choices else None
                if finish:
                    yield AIStreamChunk(
                        is_final=True,
                        finish_reason=finish,
                        usage={
                            "prompt_tokens": prompt_tokens,
                            "completion_tokens": completion_tokens,
                            "total_tokens": prompt_tokens + completion_tokens,
                        },
                    )

        except AuthenticationError as exc:
            raise AIProviderAuthError(self.name) from exc
        except RateLimitError as exc:
            raise AIProviderUnavailableError(self.name, "Rate limit exceeded") from exc
        except APIError as exc:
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
        if not self._configured or not self._client:
            raise AIProviderAuthError(self.name)

        oai_messages = self._convert_messages(messages, system_prompt)
        kwargs: dict[str, Any] = {
            "model": model or self.default_model,
            "messages": oai_messages,
        }
        if temperature is not None:
            kwargs["temperature"] = temperature
        if max_tokens:
            kwargs["max_tokens"] = max_tokens
        if tools:
            kwargs["tools"] = tools

        start = time.perf_counter()
        try:
            response = await self._client.chat.completions.create(**kwargs)
            latency_ms = (time.perf_counter() - start) * 1000
            choice = response.choices[0]
            usage = response.usage

            return AIResponse(
                content=choice.message.content or "",
                provider=self.name,
                model=response.model,
                prompt_tokens=usage.prompt_tokens if usage else 0,
                completion_tokens=usage.completion_tokens if usage else 0,
                total_tokens=usage.total_tokens if usage else 0,
                latency_ms=latency_ms,
                finish_reason=choice.finish_reason or "stop",
                raw_response=response,
            )
        except AuthenticationError as exc:
            raise AIProviderAuthError(self.name) from exc
        except RateLimitError as exc:
            raise AIProviderUnavailableError(self.name, "Rate limit exceeded") from exc
        except APIError as exc:
            raise AIProviderUnavailableError(self.name, str(exc)) from exc

    async def health_check(self) -> ProviderHealth:
        if not self._configured or not self._client:
            return ProviderHealth(
                provider_name=self.name,
                is_available=False,
                is_configured=False,
                error="API key not configured",
                models=self.list_models(),
            )
        start = time.perf_counter()
        try:
            await self._client.chat.completions.create(
                model=self.default_model,
                messages=[{"role": "user", "content": "ping"}],
                max_tokens=1,
            )
            latency_ms = (time.perf_counter() - start) * 1000
            return ProviderHealth(
                provider_name=self.name,
                is_available=True,
                is_configured=True,
                latency_ms=latency_ms,
                models=self.list_models(),
            )
        except Exception as exc:
            return ProviderHealth(
                provider_name=self.name,
                is_available=False,
                is_configured=True,
                error=str(exc),
                models=self.list_models(),
            )
