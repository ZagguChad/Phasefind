"""
POMpil Configuration
====================

Centralised application settings powered by Pydantic v2 BaseSettings.
Values are read from environment variables and/or a `.env` file located
in the project root.
"""

from __future__ import annotations

import logging
from pathlib import Path
from functools import lru_cache
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import Field

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Resolve project paths relative to *this* file's location
# backend/app/config.py  →  backend/
# ---------------------------------------------------------------------------
_BACKEND_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    """Application-wide settings.

    Reads from environment variables (case-insensitive) and an optional
    ``.env`` file at the backend root.
    """

    model_config = SettingsConfigDict(
        env_file=str(_BACKEND_DIR / ".env"),
        env_file_encoding="utf-8",
        env_prefix="POMPIL_",
        case_sensitive=False,
        extra="ignore",
    )

    # ── App ──────────────────────────────────────────────────────────────
    app_name: str = Field(default="POMpil", description="Application name")
    app_version: str = Field(default="0.1.0", description="Semantic version")
    debug: bool = Field(default=False, description="Enable debug mode")
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = Field(
        default="INFO", description="Root log level"
    )

    # ── Server ───────────────────────────────────────────────────────────
    host: str = Field(default="127.0.0.1", description="Uvicorn bind host")
    port: int = Field(default=8000, description="Uvicorn bind port")
    cors_origins: list[str] = Field(
        default=["http://localhost:3000", "http://localhost:5173", "http://127.0.0.1:3000"],
        description="Allowed CORS origins",
    )

    # ── LLM / Ollama ────────────────────────────────────────────────────
    ollama_base_url: str = Field(
        default="http://localhost:11434",
        description="Ollama API base URL",
    )
    ollama_model: str = Field(
        default="qwen3:30b-a3b",
        description="Default Ollama model for chat / reasoning",
    )
    ollama_timeout: float = Field(
        default=120.0, description="Ollama request timeout in seconds"
    )
    ollama_max_retries: int = Field(
        default=3, description="Max retry attempts for Ollama calls"
    )
    ollama_retry_base_delay: float = Field(
        default=1.0, description="Base delay (seconds) for exponential backoff"
    )

    # ── Embeddings ───────────────────────────────────────────────────────
    embedding_model: str = Field(
        default="all-MiniLM-L6-v2",
        description="Sentence-transformer model name",
    )
    embedding_device: str = Field(
        default="cpu",
        description="Device for embedding model (cpu / cuda / mps)",
    )

    # ── Database ─────────────────────────────────────────────────────────
    sqlite_path: str = Field(
        default="./data/pompil.db",
        description="SQLite database file path (relative to backend/)",
    )

    # ── ChromaDB ─────────────────────────────────────────────────────────
    chroma_persist_dir: str = Field(
        default="./data/chroma",
        description="ChromaDB persistent storage directory",
    )

    # ── File Storage ─────────────────────────────────────────────────────
    files_dir: str = Field(
        default="./data/files",
        description="Directory for uploaded / managed files",
    )
    max_upload_size_mb: int = Field(
        default=50, description="Maximum upload size in megabytes"
    )

    # ── Derived helpers ──────────────────────────────────────────────────
    @property
    def sqlite_url(self) -> str:
        """Return an async-compatible SQLite connection URL."""
        resolved = (_BACKEND_DIR / self.sqlite_path).resolve()
        return f"sqlite+aiosqlite:///{resolved}"

    @property
    def chroma_path(self) -> Path:
        """Return the resolved ChromaDB persistence path."""
        return (_BACKEND_DIR / self.chroma_persist_dir).resolve()

    @property
    def files_path(self) -> Path:
        """Return the resolved files directory path."""
        return (_BACKEND_DIR / self.files_dir).resolve()

    def ensure_directories(self) -> None:
        """Create all required data directories if they don't exist."""
        for directory in (
            (_BACKEND_DIR / self.sqlite_path).resolve().parent,
            self.chroma_path,
            self.files_path,
        ):
            directory.mkdir(parents=True, exist_ok=True)
            logger.debug("Ensured directory exists: %s", directory)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return a cached singleton of the application settings.

    The first call creates the instance; subsequent calls return the
    same object.  Use ``get_settings.cache_clear()`` in tests to reset.
    """
    settings = Settings()
    settings.ensure_directories()
    logger.info(
        "Settings loaded — app=%s  model=%s  db=%s",
        settings.app_name,
        settings.ollama_model,
        settings.sqlite_path,
    )
    return settings
