"""App settings, read from environment variables (and a local .env file).

Usage anywhere in the app:
    from app.config import settings
    settings.llm_provider
"""

from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    llm_provider: Literal["gemini", "ollama"] = "gemini"

    google_api_key: str = ""
    gemini_model: str = ""

    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "llama3.1"

    database_path: str = "data/landed.db"
    api_base_url: str = "http://localhost:8000"


settings = Settings()
