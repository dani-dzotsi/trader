from functools import lru_cache

from pydantic import ValidationError
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.core.logging import get_logger

logger = get_logger(__name__)


class Settings(BaseSettings):
    """Application configuration loaded from environment variables and .env."""

    app_name: str = "Adaptive Forex AI"
    app_env: str = "development"
    debug: bool = True
    log_level: str = "INFO"

    database_url: str

    broker: str = "EXNESS"

    mt5_login: int | None = None
    mt5_password: str | None = None
    mt5_server: str | None = None

    trading_mode: str = "demo"
    trading_enabled: bool = False

    trading_symbol: str = "EURUSD"
    primary_timeframe: str = "H4"
    entry_timeframe: str = "H1"

    max_risk_per_trade: float = 0.005
    max_daily_loss: float = 0.02
    max_drawdown: float = 0.05

    admin_api_key: str | None = None
    cors_origins: list[str] = ["http://localhost:5173", "http://127.0.0.1:5173"]

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        env_ignore_empty=True,
        extra="ignore",
    )


@lru_cache
def get_settings() -> Settings:
    """Load and cache application settings with safe happy/sad-path logging."""
    try:
        loaded = Settings()
        logger.info(
            "settings_loaded",
            extra={
                "app_env": loaded.app_env,
                "broker": loaded.broker,
                "trading_mode": loaded.trading_mode,
                "trading_enabled": loaded.trading_enabled,
                "trading_symbol": loaded.trading_symbol,
            },
        )
        return loaded
    except ValidationError as exc:
        logger.error(
            "settings_validation_failed",
            extra={"error_count": exc.error_count()},
        )
        raise
