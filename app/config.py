from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    anthropic_api_key: SecretStr | None = None
    llm_model: str = "claude-haiku-5-5"
    llm_effort: Literal["low", "medium", "high", "xhigh", "max"] = "low"
    llm_max_tokens: int = Field(default=4096, ge=256)
    llm_timeout_seconds: float = Field(default=30.0, gt=0)

    database_path: Path = Path("chat.db")
    history_turns: int = Field(default=6, ge=1)
    summary_batch_turns: int = Field(default=4, ge=1)
    memory_top_k: int = Field(default=5, ge=1)
