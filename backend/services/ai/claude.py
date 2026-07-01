"""
Lyra AI OS — Claude AI Provider
Implements Anthropic Claude 3.5 Sonnet/Opus with streaming.
"""
from __future__ import annotations

import time
from collections.abc import AsyncGenerator
from typing import Any

import anthropic
from anthropic import AsyncAnthropic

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


class ClaudeProvider(AIProvider):
    """Anthropic Claude provider with Sonnet/Opus model support."""

    def __init__(self) -> None:
        self._settings = get_settings()
        self._client: AsyncAnthropic | None = None
        self._configured = False
        self._initialize()

    def _initialize(self) -> None:
        api_key = self._settings.claude_api_key
        if not api_key:
            logger.warning("claude_not_configured", reason="CLAUDE_API_KEY not set")
            return
        try:
            self._client = AsyncAnthropic(api_key=api_key)
            self._configured = True
            logger.info("claude_initialized", model=self.default_model)
        except Exception as exc:
            logger.error("claude_init_failed", error=str(exc))

    @property
    def name(self) -> str:
        return "claude"

    @property
    def default_model(self) -> str:
        return self._settings.claude_model_sonnet

    @property
    def is_configured(self) -> bool:
        return self._configured

    def list_models(self) -> list[str]:
        return [
            self._settings.claude_model_sonnet,
            self._settings.claude_model_opus,
            "claude-3-5-haiku-20241022",
        ]

    def _convert_messages(
        self, messages: list[AIMessage]
    ) -> tuple[list[dict[str, str]], str | None]:
        """Split messages into (claude_messages, system_prompt)."""
        system_prompt: str | None = None
        claude_messages: list[dict[str, str]] = []

        for msg in messages:
            if msg.role == MessageRole.SYSTEM:
                system_prompt = msg.content
            else:
                role = "assistant" if msg.role == MessageRole.ASSISTANT else "user"
                claude_messages.append({"role": role, "content": msg.content})

        return claude_messages, system_prompt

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

        claude_messages, extracted_system = self._convert_messages(messages)
        final_system = system_prompt or extracted_system

        kwargs: dict[str, Any] = {
            "model": model or self.default_model,
            "max_tokens": max_tokens or 8096,
            "messages": claude_messages,
        }
        if final_system:
            kwargs["system"] = final_system
        if temperature is not None:
            kwargs["temperature"] = temperature

        try:
            async with self._client.messages.stream(**kwargs) as stream:
                prompt_tokens = 0
                completion_tokens = 0

                async for text in stream.text_stream:
                    yield AIStreamChunk(content=text)

                final_message = await stream.get_final_message()
                usage = final_message.usage
                prompt_tokens = usage.input_tokens
                completion_tokens = usage.output_tokens

                yield AIStreamChunk(
                    is_final=True,
                    finish_reason=final_message.stop_reason or "stop",
                    usage={
                        "prompt_tokens": prompt_tokens,
                        "completion_tokens": completion_tokens,
                        "total_tokens": prompt_tokens + completion_tokens,
                    },
                )

        except anthropic.AuthenticationError as exc:
            raise AIProviderAuthError(self.name) from exc
        except anthropic.RateLimitError as exc:
            raise AIProviderUnavailableError(self.name, "Rate limit exceeded") from exc
        except anthropic.APIError as exc:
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

        claude_messages, extracted_system = self._convert_messages(messages)
        final_system = system_prompt or extracted_system

        kwargs: dict[str, Any] = {
            "model": model or self.default_model,
            "max_tokens": max_tokens or 8096,
            "messages": claude_messages,
        }
        if final_system:
            kwargs["system"] = final_system
        if temperature is not None:
            kwargs["temperature"] = temperature

        start = time.perf_counter()
        try:
            response = await self._client.messages.create(**kwargs)
            latency_ms = (time.perf_counter() - start) * 1000

            content = "".join(
                block.text for block in response.content if hasattr(block, "text")
            )
            return AIResponse(
                content=content,
                provider=self.name,
                model=response.model,
                prompt_tokens=response.usage.input_tokens,
                completion_tokens=response.usage.output_tokens,
                total_tokens=response.usage.input_tokens + response.usage.output_tokens,
                latency_ms=latency_ms,
                finish_reason=response.stop_reason or "stop",
                raw_response=response,
            )
        except anthropic.AuthenticationError as exc:
            raise AIProviderAuthError(self.name) from exc
        except anthropic.RateLimitError as exc:
            raise AIProviderUnavailableError(self.name, "Rate limit exceeded") from exc
        except anthropic.APIError as exc:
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
            await self._client.messages.create(
                model=self.default_model,
                max_tokens=5,
                messages=[{"role": "user", "content": "ping"}],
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
