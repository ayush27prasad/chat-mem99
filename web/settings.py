from typing import Annotated

from pydantic import Field, StringConstraints, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

AccessCode = Annotated[str, StringConstraints(pattern=r"^\d{4,8}$")]


class WebSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    client_ip_header: str = "x-real-ip"
    ip_requests_per_minute: int = Field(default=60, ge=1)
    user_requests_per_minute: int = Field(default=12, ge=1)
    daily_request_cap: int = Field(default=2000, ge=1)
    access_code: AccessCode | None = None
    access_attempts_per_minute: int = Field(default=10, ge=1)

    @field_validator("access_code", mode="before")
    @classmethod
    def _blank_means_no_code(cls, value: object) -> object:
        return value or None
