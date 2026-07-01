"""
Lyra AI OS — System Router Tests
Tests /health, /api/system/info, and /api/system/providers endpoints.
"""
from __future__ import annotations

import pytest
from fastapi import FastAPI
from httpx import AsyncClient

from routers.system import router as system_router


@pytest.fixture
def system_app(app: FastAPI) -> FastAPI:
    """Add system router to test app."""
    app.include_router(system_router)
    return app


@pytest.fixture
async def system_client(system_app: FastAPI):
    from httpx import AsyncClient, ASGITransport
    async with AsyncClient(
        transport=ASGITransport(app=system_app), base_url="http://test"
    ) as ac:
        yield ac


@pytest.mark.asyncio
async def test_health_check(system_client: AsyncClient):
    """/api/system/health returns 200 with status ok."""
    resp = await system_client.get("/api/system/health")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "ok"


@pytest.mark.asyncio
async def test_app_info(system_client: AsyncClient):
    """/api/system/info returns application metadata."""
    resp = await system_client.get("/api/system/info")
    assert resp.status_code == 200
    data = resp.json()
    assert "app_name" in data
    assert "version" in data


@pytest.mark.asyncio
async def test_provider_status(system_client: AsyncClient):
    """/api/system/providers/status returns provider list."""
    resp = await system_client.get(
        "/api/system/providers/status",
        headers={"X-Device-ID": "test-device-001"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert "active_provider" in data
    assert "providers" in data
