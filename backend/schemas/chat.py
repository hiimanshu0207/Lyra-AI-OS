"""
Lyra AI OS — Chat Schemas
"""
from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class ConversationCreate(BaseModel):
    title: str | None = None
    system_prompt: str | None = None
    provider: str | None = None
    model: str | None = None
    tags: list[str] = []


class ConversationUpdate(BaseModel):
    title: str | None = None
    system_prompt: str | None = None
    provider: str | None = None
    model: str | None = None
    is_pinned: bool | None = None
    is_archived: bool | None = None
    tags: list[str] | None = None


class ConversationResponse(BaseModel):
    id: str
    title: str | None = None
    summary: str | None = None
    system_prompt: str | None = None
    provider: str | None = None
    model: str | None = None
    message_count: int = 0
    token_count: int = 0
    is_pinned: bool = False
    is_archived: bool = False
    tags: list[str] = []
    created_at: datetime | None = None
    updated_at: datetime | None = None


class MessageResponse(BaseModel):
    id: str
    conversation_id: str
    role: str
    content: str
    provider: str | None = None
    model: str | None = None
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    latency_ms: float = 0.0
    tool_calls: list[dict[str, Any]] = []
    tool_results: list[dict[str, Any]] = []
    is_error: bool = False
    error_message: str | None = None
    created_at: datetime | None = None


class ConversationDetailResponse(ConversationResponse):
    messages: list[MessageResponse] = []


class ChatMessageCreate(BaseModel):
    content: str
    conversation_id: str | None = None
    provider: str | None = None
    model: str | None = None
    system_prompt: str | None = None
    temperature: float | None = None
    max_tokens: int | None = None
    stream: bool = True
    include_memory: bool = True


class ChatResponse(BaseModel):
    message: MessageResponse
    conversation: ConversationResponse


class ConversationStreamRequest(BaseModel):
    """Body for POST /conversations/{id}/stream."""
    content: str
    provider: str | None = None
    model: str | None = None
    system_prompt: str | None = None
    temperature: float | None = None
    max_tokens: int | None = None
    include_memory: bool = True


class StreamChunk(BaseModel):
    type: str  # "token" | "done" | "error"
    content: str = ""
    message_id: str
    conversation_id: str
    provider: str = ""
    model: str = ""
    metadata: dict[str, Any] = {}
