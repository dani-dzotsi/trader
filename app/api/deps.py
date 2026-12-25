import secrets
from functools import lru_cache

from fastapi import Depends, Header, HTTPException, status

from app.core.config import Settings, get_settings
from app.core.database import get_db_engine
from app.learning.repository import LearningRepository
from app.ml.repository import MLRegistryRepository
from app.mt5.client import MT5Client
from app.mt5.mock_client import MT5MockClient
from app.risk.engine import RiskState
from app.risk.repository import RiskRepository
from app.strategies.repository import StrategyRepository

_SHARED_RISK_STATE = RiskState()


def get_risk_state() -> RiskState:
    return _SHARED_RISK_STATE


@lru_cache
def get_mt5_client() -> MT5Client:
    """Provide default MT5MockClient for local API visibility (overridable in live mode)."""
    settings = get_settings()
    return MT5MockClient(settings)


def get_learning_repo() -> LearningRepository:
    return LearningRepository(get_db_engine())


def get_strategy_repo() -> StrategyRepository:
    return StrategyRepository(get_db_engine())


def get_ml_repo() -> MLRegistryRepository:
    return MLRegistryRepository(get_db_engine())


def get_risk_repo() -> RiskRepository:
    return RiskRepository(get_db_engine())


def require_admin_api_key(
    x_api_key: str | None = Header(default=None),
    settings: Settings = Depends(get_settings),
) -> None:
    """Require matching X-API-Key header when ADMIN_API_KEY is configured."""
    if not settings.admin_api_key:
        return
    if not x_api_key or not secrets.compare_digest(x_api_key, settings.admin_api_key):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing X-API-Key",
        )
