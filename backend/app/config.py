"""Application configuration powered by pydantic-settings."""

from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Centralized runtime settings loaded from environment variables or .env."""

    model_config = SettingsConfigDict(
        env_file=("../.env", ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # OpenAI-compatible LLM configuration
    llm_api_key: str = ""
    llm_base_url: str = "https://api.openai.com/v1"
    planner_model: str = "gpt-4o"
    coder_model: str = "gpt-4o"
    llm_request_timeout_sec: int = 180
    llm_max_retries: int = 1

    # Optional explicit log file path (defaults to <sqlite_db_path.parent>/logs/backend.log)
    log_file_path: Path | None = None

    # Restricted Python subprocess sandbox limits
    sandbox_timeout_sec: int = 12
    sandbox_max_memory_mb: int = 256
    sandbox_max_retries: int = 3
    sandbox_max_concurrency: int = 4
    sandbox_max_file_size_mb: int = 8
    sandbox_tmp_dir: Path = Path("./data/sandbox_tmp")

    # Anonymous daily generation rate limits (None = unconfigured / unlimited)
    rate_limit_daily_per_uuid: int | None = None
    rate_limit_daily_total: int | None = None
    rate_limit_timezone: str = "Asia/Shanghai"

    # Local storage & LangGraph checkpoint paths
    data_dir: Path = Path("./data")
    recipes_dir: Path = Path("./data/recipes")
    presets_dir: Path = Path("./data/presets")
    sqlite_db_path: Path = Path("./data/master_chef.db")
    checkpoint_db_path: Path = Path("./data/checkpoints.db")

    # HTTP Server & CORS
    backend_host: str = "0.0.0.0"
    backend_port: int = 8000
    frontend_origin: str = "http://localhost:5173"

    @field_validator("rate_limit_daily_per_uuid", "rate_limit_daily_total", mode="before")
    @classmethod
    def _parse_optional_positive_quota(cls, value: object) -> int | None:
        if value is None:
            return None
        if isinstance(value, str):
            cleaned = value.strip()
            if not cleaned:
                return None
            try:
                value = int(cleaned)
            except ValueError as exc:
                raise ValueError("Rate limit quota must be an integer or empty") from exc
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError("Rate limit quota must be an integer or empty")
        if value < 0:
            raise ValueError("Rate limit quota cannot be negative")
        return None if value == 0 else value

    @field_validator("rate_limit_timezone", mode="before")
    @classmethod
    def _normalize_rate_limit_timezone(cls, value: object) -> str:
        if value is None:
            return "Asia/Shanghai"
        if not isinstance(value, str):
            raise ValueError("rate_limit_timezone must be a valid timezone string")
        cleaned = value.strip() or "Asia/Shanghai"
        if cleaned in ("Asia/Shanghai", "UTC"):
            return cleaned
        try:
            ZoneInfo(cleaned)
        except ZoneInfoNotFoundError as exc:
            raise ValueError(f"Unknown IANA timezone: '{cleaned}'") from exc
        return cleaned


settings = Settings()
