"""
Lyra AI OS — Memory Schemas
"""
from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class MemoryItemCreate(BaseModel):
    memory_type: str
    content: str
    summary: str | None = None
    importance_score: float = Field(default=0.5, ge=0.0, le=1.0)
    tags: list[str] = []
    metadata: dict[str, Any] = {}
    is_pinned: bool = False


class MemoryItemUpdate(BaseModel):
    content: str | None = None
    importance_score: float | None = Field(default=None, ge=0.0, le=1.0)
    is_pinned: bool | None = None
    tags: list[str] | None = None


class MemoryItemResponse(BaseModel):
    id: str
    memory_type: str
    content: str
    summary: str | None = None
    importance_score: float
    access_count: int
    tags: list[str]
    is_pinned: bool
    source_conversation_id: str | None = None
    source_device_id: str | None = None
    last_accessed_at: datetime | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None


class MemorySearchRequest(BaseModel):
    query: str
    memory_types: list[str] | None = None
    limit: int = 10
    min_score: float = 0.5


class MemorySearchResult(BaseModel):
    item: MemoryItemResponse
    similarity_score: float


class MemorySearchResponse(BaseModel):
    query: str
    total: int
    results: list[MemorySearchResult]


class ClipboardHistoryResponse(BaseModel):
    items: list[MemoryItemResponse]
    total: int
