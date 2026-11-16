"""Typed application settings, loaded from environment variables or a .env file.

Field names map to environment variables case-insensitively: ``db_url`` reads ``DB_URL``.
The budget fields are the harness limits from the master prompt; validation refuses a
configuration that would exceed them.
"""

from functools import lru_cache
from pathlib import Path

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )
    db_url: str = "postgresql+psycopg://naib:naib@localhost:5432/naib"
    db_connect_timeout_seconds: int = Field(default=5, ge=1, le=30)

    # LLM provider adapter. "gemini" needs GEMINI_API_KEY; "fake" replays a script offline.
    llm_provider: str = "gemini"
    llm_model: str = "gemini-3.5-flash"
    llm_temperature: float = Field(default=0.0, ge=0.0, le=2.0)
    llm_min_interval_seconds: float = Field(default=0.0, ge=0.0, le=120.0)
    gemini_api_key: SecretStr | None = None
    # True when the key is a Vertex AI express-mode key (the Developer API rejects those).
    gemini_use_vertex: bool = False
    fake_llm_script: Path | None = None
    # Set on a public deployment: the API then refuses to start without a lawyer code.
    require_access_code: bool = False

    # "cuda" or "cpu" loads multilingual-e5-large; "none" serves lexical retrieval only.
    embed_device: str = "cuda"

    kb_path: Path = Path("../knowledge-base")
    full_judgments_path: Path = Path("D:/naib-kb/judgments")

    tool_call_budget: int = Field(default=12, ge=1, le=12)
    token_budget: int = Field(default=200_000, gt=0)
    wall_clock_budget_seconds: int = Field(default=600, gt=0)
    ask_lawyer_timeout_hours: int = 72

    # Shows the agent/baseline toggle in the UI. Off for normal lawyer use.
    evaluation_mode: bool = False

    # Shared access codes (api/auth.py). Both unset or empty: the API is open (local use).
    lawyer_access_code: SecretStr | None = None
    student_access_code: SecretStr | None = None


@lru_cache
def get_settings() -> Settings:
    """Return the process-wide settings object."""
    return Settings()
