"""
Lyra AI OS — Application Exceptions
Domain-specific exception hierarchy for clean error handling.
"""
from __future__ import annotations

from http import HTTPStatus
from typing import Any


class LyraError(Exception):
    """Base exception for all Lyra errors."""

    def __init__(
        self,
        message: str,
        code: str = "LYRA_ERROR",
        status_code: int = HTTPStatus.INTERNAL_SERVER_ERROR,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.code = code
        self.status_code = status_code
        self.details = details or {}


# ── AI Provider Errors ────────────────────────────────────────────────────────

class AIProviderError(LyraError):
    """Base error for AI provider issues."""
    def __init__(self, message: str, provider: str, **kwargs: Any) -> None:
        super().__init__(message, code="AI_PROVIDER_ERROR", **kwargs)
        self.provider = provider
        self.details["provider"] = provider


class AIProviderUnavailableError(AIProviderError):
    """Provider is unreachable or rate-limited."""
    def __init__(self, provider: str, reason: str = "") -> None:
        super().__init__(
            f"AI provider '{provider}' is unavailable: {reason}",
            provider=provider,
            status_code=HTTPStatus.SERVICE_UNAVAILABLE,
        )
        self.code = "AI_PROVIDER_UNAVAILABLE"


class AIProviderAuthError(AIProviderError):
    """Invalid or missing API key."""
    def __init__(self, provider: str) -> None:
        super().__init__(
            f"Invalid or missing API key for provider '{provider}'",
            provider=provider,
            status_code=HTTPStatus.UNAUTHORIZED,
        )
        self.code = "AI_PROVIDER_AUTH_ERROR"


class NoAvailableProviderError(LyraError):
    """All AI providers are unavailable."""
    def __init__(self) -> None:
        super().__init__(
            "No AI providers are currently available. Check your API keys and network.",
            code="NO_AVAILABLE_PROVIDER",
            status_code=HTTPStatus.SERVICE_UNAVAILABLE,
        )


# ── Memory Errors ─────────────────────────────────────────────────────────────

class LyraMemoryError(LyraError):
    """Base error for memory operations."""
    pass


class MemoryItemNotFoundError(LyraMemoryError):
    """Memory item does not exist."""
    def __init__(self, item_id: str) -> None:
        super().__init__(
            f"Memory item '{item_id}' not found",
            code="MEMORY_NOT_FOUND",
            status_code=HTTPStatus.NOT_FOUND,
        )


# ── Plugin Errors ─────────────────────────────────────────────────────────────

class PluginError(LyraError):
    """Base error for plugin operations."""
    pass


class PluginNotFoundError(PluginError):
    """Plugin is not installed."""
    def __init__(self, plugin_id: str) -> None:
        super().__init__(
            f"Plugin '{plugin_id}' not found",
            code="PLUGIN_NOT_FOUND",
            status_code=HTTPStatus.NOT_FOUND,
        )


class PluginLoadError(PluginError):
    """Plugin failed to load."""
    def __init__(self, plugin_id: str, reason: str) -> None:
        super().__init__(
            f"Failed to load plugin '{plugin_id}': {reason}",
            code="PLUGIN_LOAD_ERROR",
        )


class PluginPermissionError(PluginError):
    """Plugin attempted to use an unauthorized permission."""
    def __init__(self, plugin_id: str, permission: str) -> None:
        super().__init__(
            f"Plugin '{plugin_id}' lacks permission '{permission}'",
            code="PLUGIN_PERMISSION_DENIED",
            status_code=HTTPStatus.FORBIDDEN,
        )


class PluginSandboxError(PluginError):
    """Plugin violated sandbox restrictions."""
    def __init__(self, plugin_id: str, violation: str) -> None:
        super().__init__(
            f"Plugin '{plugin_id}' sandbox violation: {violation}",
            code="PLUGIN_SANDBOX_VIOLATION",
            status_code=HTTPStatus.FORBIDDEN,
        )


# ── Sync Errors ───────────────────────────────────────────────────────────────

class SyncError(LyraError):
    """Base error for sync operations."""
    pass


class DeviceNotFoundError(SyncError):
    """Device is not registered or paired."""
    def __init__(self, device_id: str) -> None:
        super().__init__(
            f"Device '{device_id}' not found or not paired",
            code="DEVICE_NOT_FOUND",
            status_code=HTTPStatus.NOT_FOUND,
        )


class SyncConflictError(SyncError):
    """Sync conflict that requires user resolution."""
    def __init__(self, resource: str, local_ts: float, remote_ts: float) -> None:
        super().__init__(
            f"Sync conflict for '{resource}': local={local_ts}, remote={remote_ts}",
            code="SYNC_CONFLICT",
            status_code=HTTPStatus.CONFLICT,
        )


# ── Security Errors ───────────────────────────────────────────────────────────

class SecurityError(LyraError):
    """Base error for security operations."""
    pass


class AuthenticationError(SecurityError):
    """Authentication failed."""
    def __init__(self, reason: str = "Invalid credentials") -> None:
        super().__init__(
            reason,
            code="AUTHENTICATION_FAILED",
            status_code=HTTPStatus.UNAUTHORIZED,
        )


class AuthorizationError(SecurityError):
    """Insufficient permissions."""
    def __init__(self, action: str) -> None:
        super().__init__(
            f"You do not have permission to perform '{action}'",
            code="AUTHORIZATION_FAILED",
            status_code=HTTPStatus.FORBIDDEN,
        )


class DecryptionError(SecurityError):
    """Decryption failed — data may be corrupt or key is wrong."""
    def __init__(self) -> None:
        super().__init__(
            "Decryption failed: data may be corrupt or key mismatch",
            code="DECRYPTION_FAILED",
        )


# ── Conversation Errors ───────────────────────────────────────────────────────

class ConversationNotFoundError(LyraError):
    """Conversation does not exist."""
    def __init__(self, conversation_id: str) -> None:
        super().__init__(
            f"Conversation '{conversation_id}' not found",
            code="CONVERSATION_NOT_FOUND",
            status_code=HTTPStatus.NOT_FOUND,
        )


class MessageNotFoundError(LyraError):
    """Message does not exist."""
    def __init__(self, message_id: str) -> None:
        super().__init__(
            f"Message '{message_id}' not found",
            code="MESSAGE_NOT_FOUND",
            status_code=HTTPStatus.NOT_FOUND,
        )


# ── Validation Errors ─────────────────────────────────────────────────────────

class ValidationError(LyraError):
    """Input validation failed."""
    def __init__(self, field: str, reason: str) -> None:
        super().__init__(
            f"Validation failed for '{field}': {reason}",
            code="VALIDATION_ERROR",
            status_code=HTTPStatus.UNPROCESSABLE_ENTITY,
        )
