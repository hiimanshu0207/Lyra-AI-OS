"""
Lyra AI OS — Chat Router Tests
Tests conversation CRUD, message creation, and basic SSE stream initiation.
"""
from __future__ import annotations

import pytest
from fastapi import FastAPI
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from routers.chat import router as chat_router


@pytest.fixture
def chat_app(app: FastAPI) -> FastAPI:
    """Add chat router to test app."""
    app.include_router(chat_router)
    return app


@pytest.fixture
async def chat_client(chat_app: FastAPI):
    from httpx import AsyncClient, ASGITransport
    async with AsyncClient(
        transport=ASGITransport(app=chat_app), base_url="http://test"
    ) as ac:
        yield ac


@pytest.mark.asyncio
async def test_create_conversation(chat_client: AsyncClient, db_session: AsyncSession):
    """Creating a new conversation returns 201 with an ID."""
    resp = await chat_client.post(
        "/api/chat/conversations",
        json={"title": "Test Conversation"},
        headers={"X-Device-ID": "test-device-001"},
    )
    assert resp.status_code == 201, resp.text
    data = resp.json()
    assert "id" in data
    assert data["title"] == "Test Conversation"


@pytest.mark.asyncio
async def test_list_conversations_empty(chat_client: AsyncClient, db_session: AsyncSession):
    """Listing conversations on an empty DB returns empty list."""
    resp = await chat_client.get(
        "/api/chat/conversations",
        headers={"X-Device-ID": "test-device-001"},
    )
    assert resp.status_code == 200
    data = resp.json()
    # The endpoint returns a plain list, not a paginated wrapper
    assert isinstance(data, list)
    assert len(data) == 0


@pytest.mark.asyncio
async def test_create_and_retrieve_conversation(chat_client: AsyncClient, db_session: AsyncSession):
    """Create a conversation then retrieve it by ID."""
    create_resp = await chat_client.post(
        "/api/chat/conversations",
        json={"title": "Hello Lyra"},
        headers={"X-Device-ID": "test-device-001"},
    )
    assert create_resp.status_code == 201
    conv_id = create_resp.json()["id"]

    get_resp = await chat_client.get(
        f"/api/chat/conversations/{conv_id}",
        headers={"X-Device-ID": "test-device-001"},
    )
    assert get_resp.status_code == 200
    assert get_resp.json()["id"] == conv_id


@pytest.mark.asyncio
async def test_get_nonexistent_conversation(chat_client: AsyncClient, db_session: AsyncSession):
    """Requesting a non-existent conversation returns 404."""
    resp = await chat_client.get(
        "/api/chat/conversations/nonexistent-id",
        headers={"X-Device-ID": "test-device-001"},
    )
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_update_conversation(chat_client: AsyncClient, db_session: AsyncSession):
    """Update a conversation's title."""
    create_resp = await chat_client.post(
        "/api/chat/conversations",
        json={"title": "Original Title"},
        headers={"X-Device-ID": "test-device-001"},
    )
    conv_id = create_resp.json()["id"]

    patch_resp = await chat_client.patch(
        f"/api/chat/conversations/{conv_id}",
        json={"title": "Updated Title"},
        headers={"X-Device-ID": "test-device-001"},
    )
    assert patch_resp.status_code == 200
    assert patch_resp.json()["title"] == "Updated Title"


@pytest.mark.asyncio
async def test_delete_conversation(chat_client: AsyncClient, db_session: AsyncSession):
    """Delete a conversation returns 204."""
    create_resp = await chat_client.post(
        "/api/chat/conversations",
        json={"title": "To Delete"},
        headers={"X-Device-ID": "test-device-001"},
    )
    conv_id = create_resp.json()["id"]

    del_resp = await chat_client.delete(
        f"/api/chat/conversations/{conv_id}",
        headers={"X-Device-ID": "test-device-001"},
    )
    assert del_resp.status_code == 204

    # Verify it's gone
    get_resp = await chat_client.get(
        f"/api/chat/conversations/{conv_id}",
        headers={"X-Device-ID": "test-device-001"},
    )
    assert get_resp.status_code == 404
