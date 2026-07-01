"""
Lyra AI OS — Test Fixtures and Shared Infrastructure
Provides an in-memory SQLite app, test client, and mock services.
"""
from __future__ import annotations

import asyncio
import os
from typing import AsyncGenerator

import pytest
import pytest_asyncio
from fastapi import FastAPI
from httpx import AsyncClient, ASGITransport
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.orm import sessionmaker

# Use in-memory SQLite for all tests — no leftover files
os.environ.setdefault("DATABASE_URL", "sqlite+aiosqlite:///:memory:")
os.environ.setdefault("ENVIRONMENT", "testing")
os.environ.setdefault("SECRET_KEY", "a" * 64)
os.environ.setdefault("ENCRYPTION_KEY", "b" * 64)
os.environ.setdefault("LOG_LEVEL", "ERROR")
os.environ.setdefault("PLUGINS_ENABLED", "false")
os.environ.setdefault("SYNC_ENABLED", "false")
os.environ.setdefault("FIREBASE_ENABLED", "false")
os.environ.setdefault("MCP_ENABLED", "false")
os.environ.setdefault("MEMORY_ENABLED", "true")
os.environ.setdefault("DEFAULT_PROVIDER", "ollama")  # least likely to need a real key


@pytest.fixture(scope="session")
def event_loop():
    """Single event loop for the entire test session."""
    loop = asyncio.new_event_loop()
    yield loop
    loop.close()


@pytest_asyncio.fixture(scope="function")
async def db_session() -> AsyncGenerator[AsyncSession, None]:
    """Creates an in-memory SQLite database with all tables, yields a session."""
    from database import Base

    engine = create_async_engine(
        "sqlite+aiosqlite:///:memory:",
        echo=False,
        connect_args={"check_same_thread": False},
    )
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    async_session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with async_session() as session:
        yield session

    await engine.dispose()


@pytest_asyncio.fixture(scope="function")
async def app(db_session: AsyncSession) -> FastAPI:
    """Create a minimal test FastAPI app with mocked services."""
    from fastapi import FastAPI, Request
    from fastapi.responses import JSONResponse
    from core.exceptions import LyraError

    test_app = FastAPI()

    # Minimal mock services on app.state
    class MockEventBus:
        async def emit(self, *args, **kwargs): pass

    class MockMemoryManager:
        async def get_context_for_conversation(self, *args, **kwargs): return ""
        async def store_conversation_memory(self, *args, **kwargs): pass
        def deserialize_tags(self, item): return []

    class MockProviderRouter:
        async def stream_chat(self, *a, **kw):
            async def _gen():
                from services.ai.base import AIStreamChunk
                yield AIStreamChunk(content="Hello", is_final=False)
                yield AIStreamChunk(content="", is_final=True, finish_reason="stop")
            return _gen()

        async def complete(self, *a, **kw):
            from services.ai.base import AIResponse
            return AIResponse(content="Mock response", provider="mock", model="mock")

        def get_current_provider(self): return "mock"
        def get_active_provider(self): return "mock"
        def get_all_providers(self): return []
        def get_all_health(self): return {}
        async def switch_provider(self, *a, **kw):
            from services.ai.base import ProviderHealth
            return ProviderHealth(provider_name="mock", is_available=True, is_configured=True)

    class MockAuditService:
        async def log(self, *a, **kw): pass
        async def log_ai_request(self, *a, **kw): pass
        async def log_plugin_invocation(self, *a, **kw): pass
        async def log_device_pair(self, *a, **kw): pass

    test_app.state.event_bus = MockEventBus()
    test_app.state.memory_manager = MockMemoryManager()
    test_app.state.provider_router = MockProviderRouter()
    test_app.state.audit_service = MockAuditService()
    test_app.state.db_session = db_session

    @test_app.exception_handler(LyraError)
    async def lyra_error_handler(request: Request, exc: LyraError):
        return JSONResponse(
            status_code=exc.status_code,
            content={"error": exc.code, "message": exc.message, "details": exc.details},
        )

    # Override DB dependency
    from database import get_db
    async def override_get_db():
        yield db_session
    test_app.dependency_overrides[get_db] = override_get_db

    return test_app


@pytest_asyncio.fixture(scope="function")
async def client(app: FastAPI) -> AsyncGenerator[AsyncClient, None]:
    """HTTPX async test client for the test app."""
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as ac:
        yield ac
