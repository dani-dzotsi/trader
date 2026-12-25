from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.health import router as health_router
from app.api.monitoring import router as monitoring_router
from app.core.config import get_settings
from app.core.logging import configure_logging, get_logger

logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    """Manage application startup and shutdown lifecycle events."""
    settings = get_settings()
    configure_logging(log_level=settings.log_level, app_env=settings.app_env)
    logger.info(
        "application_startup",
        extra={
            "app_name": settings.app_name,
            "app_env": settings.app_env,
            "trading_mode": settings.trading_mode,
            "trading_enabled": settings.trading_enabled,
        },
    )
    try:
        yield
    except Exception as exc:
        logger.exception(
            "application_runtime_error",
            extra={"error_type": type(exc).__name__},
        )
        raise
    finally:
        logger.info("application_shutdown", extra={"app_name": settings.app_name})


def create_app() -> FastAPI:
    """Create and configure the FastAPI application instance."""
    settings = get_settings()
    configure_logging(log_level=settings.log_level, app_env=settings.app_env)

    application = FastAPI(
        title=settings.app_name,
        version="0.1.0",
        lifespan=lifespan,
    )
    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    application.include_router(health_router)
    application.include_router(monitoring_router)
    return application


app = create_app()
