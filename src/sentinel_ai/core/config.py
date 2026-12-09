from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import (
    BaseSettings,
    SettingsConfigDict,
)


class Settings(BaseSettings):
    app_name: str = "Sentinel AI"

    app_version: str = "0.1.0"

    environment: Literal[
        "development",
        "testing",
        "production",
    ] = "development"

    log_level: Literal[
        "DEBUG",
        "INFO",
        "WARNING",
        "ERROR",
        "CRITICAL",
    ] = "INFO"

    max_agent_steps: int = Field(
        default=20,
        ge=1,
        le=100,
    )

    request_timeout_seconds: float = Field(
        default=60.0,
        gt=0,
        le=300,
    )

    model_config = SettingsConfigDict(
        env_file=".env",
        env_prefix="SENTINEL_",
        extra="ignore",
    )

    llm_model: str = "gpt-6-luna"

    llm_api_key: SecretStr | None = None

    llm_max_retries: int = Field(
        default=2,
        ge=0,
        le=5,
    )

    prometheus_url: str = "http://127.0.0.1:9090"

    tool_timeout_seconds: float = Field(
        default=10.0,
        gt=0,
        le=60,
    )
    observability_mcp_url: str = "http://127.0.0.1:8002/mcp"
    mcp_timeout_seconds: float = Field(default=15.0, gt=0, le=60)

    jaeger_url: str = "http://127.0.0.1:16686"

    loki_url: str = "http://127.0.0.1:3100"

    github_repository: str = ""

    github_token: SecretStr | None = None

    custom_mcp_url: str | None = None
    custom_service: str = Field(
        default="booking-service", pattern=r"^[a-zA-Z0-9_.-]{1,100}$"
    )
    custom_prometheus_url: str | None = None
    custom_prometheus_token: SecretStr | None = None
    custom_prometheus_job: str = Field(
        default="booking-service", min_length=1, max_length=100
    )
    custom_request_counter: str = Field(
        default="http_requests_total", pattern=r"^[a-zA-Z_:][a-zA-Z0-9_:]*$"
    )
    custom_status_label: str = Field(
        default="status", pattern=r"^[a-zA-Z_][a-zA-Z0-9_]*$"
    )
    operator_username: str = "operator"
    operator_password_hash: SecretStr | None = None

    redis_url: str = "redis://127.0.0.1:6379/0"

    jwt_secret_key: SecretStr = SecretStr("dev-insecure-secret-change-in-prod")

    jwt_algorithm: str = "HS256"

    jwt_expire_minutes: int = Field(default=60, ge=1, le=1440)

    rate_limit_requests_per_minute: int = Field(default=60, ge=1, le=10000)

    database_url: str = "postgresql://sentinel:sentinel@127.0.0.1:5432/sentinel"


@lru_cache
def get_settings() -> Settings:
    return Settings()


observability_mcp_url: str = "http://127.0.0.1:8002/mcp"

mcp_timeout_seconds: float = Field(
    default=15.0,
    gt=0,
    le=60,
)
