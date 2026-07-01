"""
Lyra AI OS — FastAPI Application Entry Point
Wires all services together and manages the full application lifecycle.
"""
from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from pathlib import Path

import uvicorn
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from config import get_settings
from core.exceptions import LyraError
from core.logging import configure_logging, get_logger
from database import close_db, init_db

logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application startup and shutdown lifecycle."""
    settings = get_settings()
    configure_logging()

    logger.info("lyra_starting", version=settings.app_version)

    # ── Initialize Database ────────────────────────────────────────────────
    await init_db()
    logger.info("database_initialized")

    # ── Initialize Services ────────────────────────────────────────────────
    from core.events import get_event_bus
    from services.ai.router import ProviderRouter
    from services.memory.embeddings import EmbeddingService
    from services.memory.manager import MemoryManager
    from services.plugins.event_bus import PluginEventBus
    from services.plugins.loader import PluginLoader
    from services.plugins.registry import PluginRegistry
    from services.plugins.sandbox import PluginSandbox
    from services.security.audit import AuditService
    from services.security.auth import AuthService
    from services.security.encryption import EncryptionService
    from services.security.key_store import KeyStoreService
    from services.sync.conflict_resolver import ConflictResolver
    from services.sync.device_registry import DeviceRegistryService
    from services.sync.firebase import FirebaseSyncService
    from services.sync.hybrid_router import HybridSyncRouter
    from services.sync.lan_discovery import LANDiscovery
    from services.sync.offline_queue import OfflineQueue

    # Security
    key_store = KeyStoreService()
    encryption_key = key_store.get_encryption_key() or settings.encryption_key
    encryption_service = EncryptionService(encryption_key)
    auth_service = AuthService()
    audit_service = AuditService()

    # Memory
    embedding_service = EmbeddingService(settings.memory_embedding_model)
    memory_manager = MemoryManager(embedding_service)

    # Initialize memory index from DB
    from database import get_db_session
    async with get_db_session() as session:
        await memory_manager.initialize(session)

    # AI Provider Router
    provider_router = ProviderRouter()
    await provider_router.start()

    # Sync
    conflict_resolver = ConflictResolver()
    offline_queue = OfflineQueue()

    firebase_sync = None
    if settings.firebase_enabled and settings.firebase_credentials_path:
        firebase_sync = FirebaseSyncService(
            settings.firebase_credentials_path,
            settings.firebase_project_id,
        )
        firebase_sync.initialize()

    lan_discovery = LANDiscovery()
    hybrid_sync_router = HybridSyncRouter(
        encryption_service=encryption_service,
        lan_discovery=lan_discovery,
        offline_queue=offline_queue,
        conflict_resolver=conflict_resolver,
        firebase_sync=firebase_sync,
    )
    device_registry = DeviceRegistryService(auth_service)

    if settings.sync_enabled:
        await hybrid_sync_router.start()

    # Plugins
    plugin_event_bus = PluginEventBus()
    plugin_registry = PluginRegistry()
    plugin_sandbox = PluginSandbox(settings.plugin_sandbox_enabled)
    plugins_path = Path(settings.plugins_dir).resolve()
    plugin_loader = PluginLoader(
        plugins_dir=plugins_path,
        registry=plugin_registry,
        sandbox=plugin_sandbox,
        event_bus=plugin_event_bus,
    )

    if settings.plugins_enabled:
        await plugin_loader.discover_and_register()
        await plugin_loader.load_all()

    # ── Attach to app state ────────────────────────────────────────────────
    app.state.event_bus = get_event_bus()
    app.state.encryption_service = encryption_service
    app.state.key_store = key_store
    app.state.audit_service = audit_service
    app.state.auth_service = auth_service
    app.state.embedding_service = embedding_service
    app.state.memory_manager = memory_manager
    app.state.provider_router = provider_router
    app.state.lan_discovery = lan_discovery
    app.state.hybrid_sync_router = hybrid_sync_router
    app.state.offline_queue = offline_queue
    app.state.device_registry = device_registry
    app.state.conflict_resolver = conflict_resolver
    app.state.plugin_event_bus = plugin_event_bus
    app.state.plugin_registry = plugin_registry
    app.state.plugin_sandbox = plugin_sandbox
    app.state.plugin_loader = plugin_loader

    logger.info("lyra_ready", port=settings.port)

    yield  # Application runs here

    # ── Shutdown ────────────────────────────────────────────────────────────
    logger.info("lyra_shutting_down")

    await provider_router.stop()
    if settings.sync_enabled:
        await hybrid_sync_router.stop()

    await close_db()
    logger.info("lyra_stopped")


def create_app() -> FastAPI:
    settings = get_settings()

    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        description="Lyra AI OS — Cross-Device AI Assistant Backend",
        lifespan=lifespan,
        docs_url="/api/docs" if not settings.is_production() else None,
        redoc_url="/api/redoc" if not settings.is_production() else None,
    )

    # ── CORS ──────────────────────────────────────────────────────────────
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=settings.cors_allow_credentials,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # ── Global Exception Handler ───────────────────────────────────────────
    @app.exception_handler(LyraError)
    async def lyra_error_handler(request: Request, exc: LyraError):
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "error": exc.code,
                "message": exc.message,
                "details": exc.details,
            },
        )

    @app.exception_handler(Exception)
    async def generic_error_handler(request: Request, exc: Exception):
        logger.error("unhandled_exception", error=str(exc), path=request.url.path)
        return JSONResponse(
            status_code=500,
            content={"error": "INTERNAL_ERROR", "message": "An unexpected error occurred"},
        )

    # ── Register Routers ───────────────────────────────────────────────────
    from routers.chat import router as chat_router
    from routers.memory import router as memory_router
    from routers.plugins import router as plugins_router
    from routers.sync import router as sync_router
    from routers.system import router as system_router

    app.include_router(chat_router)
    app.include_router(memory_router)
    app.include_router(plugins_router)
    app.include_router(sync_router)
    app.include_router(system_router)

    @app.get("/")
    async def root():
        return {"message": f"Lyra AI OS v{settings.app_version}", "status": "running"}

    @app.get("/health")
    async def root_health():
        """Root-level health check alias (Docker/k8s compatible)."""
        from datetime import datetime, timezone
        return {
            "status": "ok",
            "app": settings.app_name,
            "version": settings.app_version,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }

    return app


app = create_app()


if __name__ == "__main__":
    settings = get_settings()
    uvicorn.run(
        "main:app",
        host=settings.host,
        port=settings.port,
        reload=settings.reload,
        log_level=settings.log_level.value.lower(),
        access_log=not settings.is_production(),
    )
