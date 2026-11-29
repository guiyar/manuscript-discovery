import os
from pathlib import Path
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings validated from MANUSCRIPT_* environment variables."""

    model_config = SettingsConfigDict(env_prefix="MANUSCRIPT_")

    db_path: Path = Path("library.sqlite")
    font_dir: Path | None = None  # If set, ignore system fonts.
    static_dir: Path | None = None  # Override automatic asset selection.
    typst_bin: str = "typst"
    max_verses: int = Field(3000, ge=1, le=10_000)
    max_concurrent: int = Field(default_factory=lambda: os.cpu_count() or 1, ge=1)
    typst_jobs: int | None = Field(None, ge=1)
    max_waiting: int = Field(16, ge=0)
    timeout_s: float = Field(30.0, gt=0, le=300)  # Per compiler invocation.
    preview_pages: int = Field(6, ge=1, le=20)
    preview_ppi: int = Field(96, ge=48, le=200)
    max_pdf_mb: int = Field(32, ge=1, le=1024)
    max_preview_mb: int = Field(32, ge=1, le=1024)  # Combined PNG size.
    preview_cache_mb: float = Field(64, gt=0)
    limit_concurrency: int = Field(64, ge=2)  # Uvicorn connections or tasks.
    host: str = "127.0.0.1"
    port: int = Field(8000, ge=1, le=65535)
    unix_socket: Path | None = None  # Replaces the TCP listener.
    trusted_proxies: str | None = None
    log_level: Literal["debug", "info", "warning", "error"] = "info"

    @field_validator("unix_socket")
    @classmethod
    def _socket_path_is_absolute(cls, path: Path | None) -> Path | None:
        if path is not None and not path.is_absolute():
            raise ValueError("must be an absolute path")
        return path

    @property
    def forwarded_allow_ips(self) -> str:
        """Trust loopback over TCP; Unix socket access is controlled by file permissions."""
        if self.trusted_proxies is not None:
            return self.trusted_proxies
        return "*" if self.unix_socket else "127.0.0.1"
