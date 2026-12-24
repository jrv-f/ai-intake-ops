"""Configuración centralizada con pydantic-settings."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=BASE_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "AI Intake Ops"
    app_env: str = "development"
    log_level: str = "INFO"

    database_url: str = f"sqlite:///{BASE_DIR / 'data' / 'intake.db'}"
    ai_provider: Literal["offline", "openai", "anthropic"] = "offline"

    openai_api_key: str = ""
    openai_model: str = "gpt-4o-mini"

    anthropic_api_key: str = ""
    anthropic_model: str = "claude-3-5-haiku-latest"

    webhook_secret: str = ""
    eval_cases_path: Path = BASE_DIR / "data" / "eval_cases.json"


@lru_cache
def get_settings() -> Settings:
    return Settings()
