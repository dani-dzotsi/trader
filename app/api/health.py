from collections.abc import Callable

from fastapi import APIRouter, Depends, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from app.core.config import Settings, get_settings
from app.core.database import check_database_health, get_db_engine
from app.core.logging import get_logger

logger = get_logger(__name__)

router = APIRouter(tags=["health"])


class HealthResponse(BaseModel):
    status: str
    application: str
    environment: str
    trading_mode: str
    trading_enabled: bool
    dependencies: dict[str, str]


def get_db_health_checker() -> Callable[[], bool]:
    """Provide a zero-arg callable for checking database health (overridable in tests)."""
    engine = get_db_engine()
    return lambda: check_database_health(engine)


@router.get("/health", response_model=HealthResponse)
def health_check(
    settings: Settings = Depends(get_settings),
    db_healthy_fn: Callable[[], bool] = Depends(get_db_health_checker),
) -> JSONResponse:
    """Report application and dependency health status."""
    db_ok = db_healthy_fn()
    overall_status = "healthy" if db_ok else "degraded"
    http_status = status.HTTP_200_OK if db_ok else status.HTTP_503_SERVICE_UNAVAILABLE

    payload = HealthResponse(
        status=overall_status,
        application=settings.app_name,
        environment=settings.app_env,
        trading_mode=settings.trading_mode,
        trading_enabled=settings.trading_enabled,
        dependencies={"database": "healthy" if db_ok else "unhealthy"},
    )

    if db_ok:
        logger.info("health_check_completed", extra={"status": overall_status})
    else:
        logger.warning("health_check_degraded", extra={"status": overall_status})

    return JSONResponse(status_code=http_status, content=payload.model_dump())
