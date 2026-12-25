"""Application configuration loaded from environment variables and .env."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Literal, Optional

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Typed application settings."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # LLM Providers
    LLM_PROVIDER: Literal["auto", "openrouter", "groq"] = "auto"
    OPENROUTER_API_KEY: str = Field(default="", repr=False)
    OPENROUTER_MODEL: str = Field(default="openai/gpt-4.1-mini")
    GROQ_API_KEY: str = Field(default="", repr=False)
    GROQ_MODEL: str = Field(default="llama-3.1-8b-instant")

    # Embedding & Reranking
    EMBEDDING_PROVIDER: Literal["local", "openrouter", "database"] = "database" if os.getenv("RENDER") else "local"
    EMBEDDING_MODEL: str = Field(default="all-MiniLM-L6-v2")
    RERANK_MODEL: str = Field(default="cross-encoder/ms-marco-MiniLM-L-6-v2")

    # Database & Vector Store
    DATABASE_URL: str = Field(default="sqlite:///./adaptive_tutor.db")
    QDRANT_URL: str = Field(default="local")
    QDRANT_PATH: str = Field(default="./qdrant_data")
    QDRANT_API_KEY: Optional[str] = Field(default=None)
    QDRANT_COLLECTION_NAME: str = Field(default="study_documents")

    # Storage
    UPLOAD_DIR: str = Field(default="./uploads")
    MAX_FILE_SIZE_MB: int = Field(default=50, ge=1, le=500)

    # RAG & Generation Parameters
    CHAT_MAX_OUTPUT_TOKENS: int = Field(default=4096, ge=256, le=16384)
    VECTOR_SEARCH_TOP_K: int = Field(default=5, ge=1, le=50)
    RERANK_TOP_K: int = Field(default=3, ge=1, le=20)
    ENABLE_RERANKING: bool = False
    ENABLE_QUERY_REWRITE: bool = False
    CHUNK_SIZE: int = Field(default=512, ge=100, le=4000)
    CHUNK_OVERLAP: int = Field(default=50, ge=0, le=1000)
    CONFIDENCE_THRESHOLD: float = Field(default=0.3, ge=0.0, le=1.0)
    DEBUG: bool = False

    def active_llm_provider(self) -> Optional[Literal["openrouter", "groq"]]:
        """Return the active LLM provider based on preference and configured API keys."""
        has_openrouter = bool(self.OPENROUTER_API_KEY.strip())
        has_groq = bool(self.GROQ_API_KEY.strip())
        if self.LLM_PROVIDER == "openrouter":
            return "openrouter" if has_openrouter else None
        if self.LLM_PROVIDER == "groq":
            return "groq" if has_groq else None
        if has_openrouter:
            return "openrouter"
        if has_groq:
            return "groq"
        return None


_cached_settings: Optional[Settings] = None
_cached_env_mtime: Optional[float] = None


def _env_mtime(env_path: str = ".env") -> Optional[float]:
    path = Path(env_path)
    try:
        return path.stat().st_mtime if path.exists() else None
    except OSError:
        return None


def get_settings() -> Settings:
    """Return cached settings, auto-reloading if .env changed on disk."""
    global _cached_settings, _cached_env_mtime
    current_mtime = _env_mtime()
    if _cached_settings is None or current_mtime != _cached_env_mtime:
        _cached_settings = Settings()
        _cached_env_mtime = current_mtime
        os.makedirs(_cached_settings.UPLOAD_DIR, exist_ok=True)
    return _cached_settings


def reload_settings() -> Settings:
    """Clear settings cache and reload from environment / .env."""
    global _cached_settings, _cached_env_mtime
    _cached_settings = None
    _cached_env_mtime = None
    return get_settings()


def update_env_file(updates: dict[str, str], env_path: str | Path = ".env") -> Settings:
    """Persist configuration updates to .env, apply to os.environ, and reload settings."""
    path = Path(env_path)
    lines: list[str] = []
    if path.exists():
        lines = path.read_text(encoding="utf-8").splitlines()

    remaining = {k: str(v) for k, v in updates.items()}
    new_lines: list[str] = []
    for line in lines:
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            new_lines.append(line)
            continue
        key, _ = stripped.split("=", 1)
        key = key.strip()
        if key in remaining:
            new_lines.append(f"{key}={remaining.pop(key)}")
        else:
            new_lines.append(line)

    for key, val in remaining.items():
        new_lines.append(f"{key}={val}")

    path.write_text("\n".join(new_lines) + "\n", encoding="utf-8")
    for key, val in updates.items():
        os.environ[key] = str(val)
    return reload_settings()
