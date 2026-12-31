"""Application settings, read from the environment or the project's .env file."""

from pathlib import Path
from typing import Annotated, Any, Literal
from urllib.parse import urlsplit

from pydantic import BeforeValidator, Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[2]
LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}


def _split_commas(value: Any) -> Any:
    if isinstance(value, str):
        return [item.strip().rstrip("/") for item in value.split(",") if item.strip()]
    return value


def _is_safe_url(url: str) -> bool:
    try:
        parts = urlsplit(url)
        host = parts.hostname
    except ValueError:
        return False
    return bool(host) and (
        parts.scheme == "https" or (parts.scheme == "http" and host in LOCAL_HOSTS)
    )


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="LOCALLEAF_",
        env_file=PROJECT_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
        # A startup error must not print a provider URL that contains a key.
        hide_input_in_errors=True,
    )

    user_agent: str = Field(
        default="LocalLeaf/1.0 (+https://github.com/harshithareddy0008)", min_length=5
    )
    cors_origins: Annotated[list[str], NoDecode, BeforeValidator(_split_commas)] = [
        "http://localhost:5175",
        "http://127.0.0.1:5175",
    ]
    # Proxies in front of the API that append to X-Forwarded-For. With 0 the header is ignored.
    trusted_proxy_hops: int = Field(default=0, ge=0, le=5)
    visitor_searches_per_minute: int = Field(default=10, ge=1, le=600)
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"

    nominatim_url: str = "https://nominatim.openstreetmap.org"
    nominatim_timeout_s: float = Field(default=10, gt=0)
    # The usage policy allows at most one request per second for the whole application.
    nominatim_min_interval_s: float = Field(default=1.1, ge=1.0)
    nominatim_max_queue_s: float = Field(default=8, ge=0)
    nominatim_retry_delay_s: float = Field(default=2, ge=0)
    location_cache_ttl_s: float = Field(default=86_400, ge=0)

    # Secret because some providers expect the API key inside the URL.
    overpass_url: SecretStr = SecretStr("https://overpass.private.coffee/api/interpreter")
    overpass_timeout_s: int = Field(default=15, ge=1, le=60)
    # The defaults match the free Overpass.ch plan. Raise them only if the provider allows it.
    overpass_max_concurrency: int = Field(default=1, ge=1, le=10)
    overpass_max_per_minute: int = Field(default=30, ge=1, le=600)
    # Stays below the free plan's 10,000 requests a month. The provider's own count decides.
    overpass_daily_budget: int = Field(default=300, ge=1)
    overpass_max_queue_s: float = Field(default=15, ge=0)
    # Busy Overpass servers ask clients to wait ten seconds before trying again.
    overpass_retry_delay_s: float = Field(default=10, ge=0)
    business_cache_ttl_s: float = Field(default=600, ge=0)

    provider_max_attempts: int = Field(default=2, ge=1, le=3)
    provider_result_limit: int = Field(default=1000, ge=1, le=5000)
    response_result_limit: int = Field(default=200, ge=1, le=1000)

    @field_validator("nominatim_url", "overpass_url")
    @classmethod
    def _provider_url_is_safe(cls, value: str | SecretStr) -> str | SecretStr:
        url = value.get_secret_value() if isinstance(value, SecretStr) else value
        if not _is_safe_url(url):
            # The address is left out because it may contain a key.
            raise ValueError("must be a complete https:// address")
        return value
