"""
Lyra AI OS — Abstract AI Provider Base Class
All AI providers implement this interface. The router uses only this interface.
"""
from __future__ import annotations

import time
from abc import ABC, abstractmethod
from collections.abc import AsyncGenerator
from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class MessageRole(str, Enum):
    USER = "user"
    ASSISTANT = "assistant"
    SYSTEM = "system"
    TOOL = "tool"


@dataclass
class AIMessage:
    """Universal message format across all providers."""
    role: MessageRole
    content: str
    tool_calls: list[dict[str, Any]] = field(default_factory=list)
    tool_results: list[dict[str, Any]] = field(default_factory=list)
    name: str | None = None  # For tool messages

    def to_dict(self) -> dict[str, Any]:
        return {
            "role": self.role.value,
            "content": self.content,
        }


@dataclass
class AIStreamChunk:
    """A single token or event from a streaming response."""
    content: str = ""
    is_final: bool = False
    finish_reason: str | None = None
    usage: dict[str, int] | None = None
    tool_calls: list[dict[str, Any]] = field(default_factory=list)


@dataclass
class AIResponse:
    """Complete (non-streaming) AI response."""
    content: str
    provider: str
    model: str
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    latency_ms: float = 0.0
    finish_reason: str = "stop"
    tool_calls: list[dict[str, Any]] = field(default_factory=list)
    raw_response: Any = None


@dataclass
class ProviderHealth:
    """Health and capability status of a provider."""
    provider_name: str
    is_available: bool
    is_configured: bool
    latency_ms: float | None = None
    error: str | None = None
    models: list[str] = field(default_factory=list)
    last_checked_at: float = field(default_factory=time.time)


class AIProvider(ABC):
    """
    Abstract base for all AI providers.
    Implementations must be stateless and thread-safe.
    """

    @property
    @abstractmethod
    def name(self) -> str:
        """Short provider name (e.g. 'gemini', 'claude')."""

    @property
    @abstractmethod
    def default_model(self) -> str:
        """Default model to use when none is specified."""

    @property
    @abstractmethod
    def is_configured(self) -> bool:
        """True if the provider has valid credentials."""

    @abstractmethod
    async def stream_chat(
        self,
        messages: list[AIMessage],
        model: str | None = None,
        system_prompt: str | None = None,
        temperature: float | None = None,
        max_tokens: int | None = None,
        tools: list[dict[str, Any]] | None = None,
    ) -> AsyncGenerator[AIStreamChunk, None]:
        """Stream a chat response token by token."""
        # Note: implementations must be async generators

    @abstractmethod
    async def complete(
        self,
        messages: list[AIMessage],
        model: str | None = None,
        system_prompt: str | None = None,
        temperature: float | None = None,
        max_tokens: int | None = None,
        tools: list[dict[str, Any]] | None = None,
    ) -> AIResponse:
        """Return a complete (non-streaming) response."""

    @abstractmethod
    async def health_check(self) -> ProviderHealth:
        """Check if the provider is reachable and responsive."""

    @abstractmethod
    def list_models(self) -> list[str]:
        """Return list of supported model identifiers."""

    async def count_tokens(self, text: str) -> int:
        """Estimate token count. Default uses word-based approximation."""
        # Rough approximation: 1 token ≈ 0.75 words
        return int(len(text.split()) / 0.75)
