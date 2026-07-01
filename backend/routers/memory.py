"""
Lyra AI OS — Memory Router
CRUD, search, and clipboard history endpoints.
"""
from __future__ import annotations

import json

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.ext.asyncio import AsyncSession

from core.dependencies import PaginationParams, get_current_device_id
from database import get_db
from repositories.memory import MemoryRepository
from schemas.memory import (
    ClipboardHistoryResponse,
    MemoryItemCreate,
    MemoryItemResponse,
    MemoryItemUpdate,
    MemorySearchRequest,
    MemorySearchResponse,
    MemorySearchResult,
)

router = APIRouter(prefix="/api/memory", tags=["memory"])


def _build_response(item, manager) -> MemoryItemResponse:
    return MemoryItemResponse(
        id=item.id,
        memory_type=item.memory_type,
        content=item.content,
        summary=item.summary,
        importance_score=item.importance_score,
        access_count=item.access_count,
        tags=manager.deserialize_tags(item),
        is_pinned=item.is_pinned,
        source_conversation_id=item.source_conversation_id,
        source_device_id=item.source_device_id,
        last_accessed_at=item.last_accessed_at,
        created_at=item.created_at,
        updated_at=item.updated_at,
    )


@router.post("/", response_model=MemoryItemResponse, status_code=201)
async def create_memory(
    body: MemoryItemCreate,
    request: Request,
    db: AsyncSession = Depends(get_db),
    device_id: str = Depends(get_current_device_id),
):
    manager = request.app.state.memory_manager
    item = await manager.add_memory(
        db,
        memory_type=body.memory_type,
        content=body.content,
        summary=body.summary,
        importance_score=body.importance_score,
        tags=body.tags,
        metadata=body.metadata,
        source_device_id=device_id,
        is_pinned=body.is_pinned,
    )
    return _build_response(item, manager)


@router.get("/search", response_model=MemorySearchResponse)
async def search_memory(
    request: Request,
    query: str,
    limit: int = 10,
    min_score: float = 0.5,
    db: AsyncSession = Depends(get_db),
):
    manager = request.app.state.memory_manager
    results = await manager.search_memory(db, query, limit=limit, min_score=min_score)
    return MemorySearchResponse(
        query=query,
        total=len(results),
        results=[
            MemorySearchResult(
                item=_build_response(item, manager),
                similarity_score=score,
            )
            for item, score in results
        ],
    )


@router.get("/clipboard", response_model=ClipboardHistoryResponse)
async def get_clipboard_history(
    pagination: PaginationParams = Depends(),
    db: AsyncSession = Depends(get_db),
    request: Request = None,
):
    manager = request.app.state.memory_manager
    repo = MemoryRepository(db)
    items = await repo.get_clipboard_history(skip=pagination.skip, limit=pagination.limit)
    total = await repo.count(None)
    return ClipboardHistoryResponse(
        items=[_build_response(i, manager) for i in items],
        total=total,
    )


@router.get("/{memory_id}", response_model=MemoryItemResponse)
async def get_memory(
    memory_id: str,
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    manager = request.app.state.memory_manager
    repo = MemoryRepository(db)
    item = await repo.get_by_id(memory_id)
    if not item:
        raise HTTPException(status_code=404, detail="Memory item not found")
    return _build_response(item, manager)


@router.patch("/{memory_id}", response_model=MemoryItemResponse)
async def update_memory(
    memory_id: str,
    body: MemoryItemUpdate,
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    manager = request.app.state.memory_manager
    item = await manager.update_memory(
        db,
        memory_id=memory_id,
        content=body.content,
        importance_score=body.importance_score,
        is_pinned=body.is_pinned,
        tags=body.tags,
    )
    if not item:
        raise HTTPException(status_code=404, detail="Memory item not found")
    return _build_response(item, manager)


@router.delete("/{memory_id}", status_code=204)
async def delete_memory(
    memory_id: str,
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    manager = request.app.state.memory_manager
    await manager.delete_memory(db, memory_id)
