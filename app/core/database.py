import time
from functools import lru_cache

from sqlalchemy import Engine, create_engine, text
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import get_settings
from app.core.logging import get_logger

logger = get_logger(__name__)


def create_db_engine(database_url: str) -> Engine:
    """Create a SQLAlchemy engine with connection pre-ping enabled."""
    return create_engine(database_url, pool_pre_ping=True)


@lru_cache
def get_db_engine() -> Engine:
    """Return the cached SQLAlchemy engine configured from application settings."""
    settings = get_settings()
    return create_db_engine(settings.database_url)


def check_database_health(engine: Engine) -> bool:
    """Verify PostgreSQL connectivity using a lightweight SELECT 1 probe."""
    start = time.perf_counter()
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        elapsed_ms = round((time.perf_counter() - start) * 1000, 2)
        logger.info("database_health_check_passed", extra={"latency_ms": elapsed_ms})
        return True
    except SQLAlchemyError as exc:
        elapsed_ms = round((time.perf_counter() - start) * 1000, 2)
        logger.error(
            "database_health_check_failed",
            extra={
                "latency_ms": elapsed_ms,
                "error_type": type(exc).__name__,
            },
        )
        return False
