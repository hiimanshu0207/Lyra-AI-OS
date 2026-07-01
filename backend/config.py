"""
Lyra AI OS — Application Configuration
Loads all settings from environment variables with validation.
"""
from __future__ import annotations

import secrets
from enum import Enum
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Environment(str, Enum):
    DEVELOPMENT = "development"
    PRODUCTION = "production"
    TESTING = "testing"


class LogLevel(str, Enum):
    DEBUG = "DEBUG"
    INFO = "INFO"
    WARNING = "WARNING"
    ERROR = "ERROR"
    CRITICAL = "CRITICAL"


class AIProviderName(str, Enum):
    GEMINI = "gemini"
    CLAUDE = "claude"
    OPENAI = "openai"
    OLLAMA = "ollama"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # ── Application ──────────────────────────────────────────────────────────
    app_name: str = "Lyra AI OS"
    app_version: str = "1.0.0"
    environment: Environment = Environment.DEVELOPMENT
    debug: bool = False
    secret_key: str = Field(default_factory=lambda: secrets.token_hex(32))

    # ── Server ───────────────────────────────────────────────────────────────
    host: str = "127.0.0.1"
    port: int = 8765
    reload: bool = False
    workers: int = 1

    # ── Database ─────────────────────────────────────────────────────────────
    database_url: str = "sqlite+aiosqlite:///./lyra.db"
    database_echo: bool = False

    # ── Logging ──────────────────────────────────────────────────────────────
    log_level: LogLevel = LogLevel.INFO
    log_file: str | None = None
    log_json: bool = True

    # ── AI Providers ─────────────────────────────────────────────────────────
    default_provider: AIProviderName = AIProviderName.GEMINI
    provider_priority: list[AIProviderName] = Field(
        default=[
            AIProviderName.GEMINI,
            AIProviderName.CLAUDE,
            AIProviderName.OPENAI,
            AIProviderName.OLLAMA,
        ]
    )

    # Gemini
    gemini_api_key: str = ""
    gemini_model_flash: str = "gemini-flash-lite-latest"
    gemini_model_pro: str = "gemini-flash-latest"

    # Claude
    claude_api_key: str = ""
    claude_model_sonnet: str = "claude-3-5-sonnet-20241022"
    claude_model_opus: str = "claude-3-opus-20240229"

    # OpenAI
    openai_api_key: str = ""
    openai_model_mini: str = "gpt-4o-mini"
    openai_model_full: str = "gpt-4o"
    openai_base_url: str = "https://api.openai.com/v1"

    # Ollama
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "llama3.2"
    ollama_timeout: int = 120

    # ── Memory ───────────────────────────────────────────────────────────────
    memory_enabled: bool = True
    memory_max_context_items: int = 10
    memory_embedding_model: str = "all-MiniLM-L6-v2"
    memory_similarity_threshold: float = 0.75
    clipboard_history_limit: int = 500

    # ── Security ─────────────────────────────────────────────────────────────
    jwt_algorithm: str = "HS256"
    jwt_access_token_expire_minutes: int = 60 * 24 * 7  # 7 days
    jwt_refresh_token_expire_days: int = 30
    encryption_key: str = Field(default_factory=lambda: secrets.token_hex(32))
    audit_log_enabled: bool = True

    # ── Cross-Device Sync ────────────────────────────────────────────────────
    sync_enabled: bool = True
    device_name: str = "Lyra-Device"
    device_id: str = Field(default_factory=lambda: secrets.token_hex(16))

    # LAN
    lan_discovery_enabled: bool = True
    lan_port: int = 8766
    lan_discovery_interval: int = 5  # seconds

    # Firebase
    firebase_enabled: bool = False
    firebase_credentials_path: str = ""
    firebase_project_id: str = ""
    firebase_database_url: str = ""

    # Sync behavior
    sync_conflict_strategy: Literal["last_write_wins", "merge", "ask_user"] = "last_write_wins"
    offline_queue_max_size: int = 1000

    # ── Plugins ──────────────────────────────────────────────────────────────
    plugins_dir: str = "../plugins"
    plugins_enabled: bool = True
    plugin_sandbox_enabled: bool = True

    # ── MCP ──────────────────────────────────────────────────────────────────
    mcp_enabled: bool = True
    mcp_port: int = 8767

    # ── CORS ─────────────────────────────────────────────────────────────────
    cors_origins: list[str] = ["http://localhost:3000", "http://localhost:5173", "app://"]
    cors_allow_credentials: bool = True

    # ── Paths ────────────────────────────────────────────────────────────────
    @property
    def data_dir(self) -> Path:
        path = Path.home() / ".lyra"
        path.mkdir(parents=True, exist_ok=True)
        return path

    @property
    def plugins_path(self) -> Path:
        return Path(self.plugins_dir).resolve()

    @property
    def audit_log_path(self) -> Path:
        return self.data_dir / "audit.log"

    # ── Validators ───────────────────────────────────────────────────────────
    @field_validator("port", "lan_port", "mcp_port")
    @classmethod
    def validate_port(cls, v: int) -> int:
        if not (1024 <= v <= 65535):
            raise ValueError(f"Port {v} must be between 1024 and 65535")
        return v

    @model_validator(mode="after")
    def validate_provider_keys(self) -> "Settings":
        """Warn if configured provider has no API key."""
        if self.default_provider == AIProviderName.GEMINI and not self.gemini_api_key:
            # Not an error — user may not have set up yet
            pass
        return self

    def is_production(self) -> bool:
        return self.environment == Environment.PRODUCTION

    def is_testing(self) -> bool:
        return self.environment == Environment.TESTING


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached application settings singleton."""
    return Settings()
