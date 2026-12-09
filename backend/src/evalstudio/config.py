"""Settings. Everything is read from the environment (or a local .env file)."""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import dotenv_values
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]
REPO_ROOT = BACKEND_DIR.parent
ENV_FILES = (REPO_ROOT / ".env", BACKEND_DIR / ".env")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ENV_FILES, extra="ignore", populate_by_name=True)

    database_url: str = Field(
        default=f"sqlite:///{(BACKEND_DIR / 'evalstudio.db').as_posix()}",
        validation_alias="DATABASE_URL",
    )
    models_file: Path = Field(
        default=REPO_ROOT / "models.yaml", validation_alias="EVALSTUDIO_MODELS_FILE"
    )
    models_dir: str = Field(default="", validation_alias="EVALSTUDIO_MODELS_DIR")
    llama_server_bin: str = Field(default="llama-server", validation_alias="LLAMA_SERVER_BIN")
    llama_port: int = Field(default=8081, validation_alias="EVALSTUDIO_LLAMA_PORT")
    llama_log_file: Path = Field(
        default=BACKEND_DIR / "logs" / "llama-server.log",
        validation_alias="EVALSTUDIO_LLAMA_LOG",
    )
    openai_api_key: str = Field(default="", validation_alias="OPENAI_API_KEY")
    anthropic_api_key: str = Field(default="", validation_alias="ANTHROPIC_API_KEY")
    energy_price_inr_per_kwh: float = Field(
        default=8.0, validation_alias="ENERGY_PRICE_INR_PER_KWH"
    )
    mock_only: bool = Field(default=False, validation_alias="EVALSTUDIO_MOCK_ONLY")
    # test hooks
    mock_latency_scale: float = Field(default=1.0, validation_alias="EVALSTUDIO_MOCK_LATENCY_SCALE")
    retry_backoff_s: float = Field(default=0.5, validation_alias="EVALSTUDIO_RETRY_BACKOFF_S")
    cors_origins: list[str] = ["http://127.0.0.1:3000", "http://localhost:3000"]


def get_settings() -> Settings:
    return Settings()


def env_lookup(name: str, settings: Settings | None = None) -> str:
    """Look a variable up in the process env first, then in the local .env files."""
    val = os.environ.get(name)
    if val:
        return val
    for f in ENV_FILES:
        if f.exists():
            v = dotenv_values(f).get(name)
            if v:
                return v
    if settings is not None:
        mapping = {
            "OPENAI_API_KEY": settings.openai_api_key,
            "ANTHROPIC_API_KEY": settings.anthropic_api_key,
        }
        return mapping.get(name, "") or ""
    return ""
