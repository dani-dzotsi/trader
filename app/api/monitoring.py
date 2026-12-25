from fastapi import APIRouter, Depends, HTTPException, status

from app.api.deps import (
    get_learning_repo,
    get_ml_repo,
    get_mt5_client,
    get_risk_repo,
    get_risk_state,
    get_strategy_repo,
    require_admin_api_key,
)
from app.api.schemas import (
    EmergencyStopRequest,
    EmergencyStopResponse,
    MLModelResponse,
    RiskEventResponse,
    SystemStatusResponse,
    TradeOutcomeResponse,
    TradingDecisionResponse,
)
from app.core.config import Settings, get_settings
from app.core.logging import get_logger
from app.learning.analyzer import OutcomeAnalyzer, PerformanceSummary
from app.learning.repository import LearningRepository
from app.ml.repository import MLRegistryRepository
from app.mt5.client import MT5Client
from app.mt5.exceptions import MT5Error
from app.mt5.schemas import AccountInfo, PositionInfo
from app.risk.engine import RiskState
from app.risk.repository import RiskRepository
from app.risk.schemas import RiskEventType
from app.strategies.repository import StrategyRepository

logger = get_logger(__name__)

router = APIRouter(prefix="/api", tags=["monitoring"])


@router.get("/status", response_model=SystemStatusResponse)
def get_system_status(
    settings: Settings = Depends(get_settings),
    mt5_client: MT5Client = Depends(get_mt5_client),
    risk_state: RiskState = Depends(get_risk_state),
) -> SystemStatusResponse:
    return SystemStatusResponse(
        application=settings.app_name,
        environment=settings.app_env,
        trading_mode=settings.trading_mode,
        trading_enabled=settings.trading_enabled,
        trading_symbol=settings.trading_symbol,
        emergency_stop_active=risk_state.emergency_stop_active,
        emergency_stop_reason=risk_state.emergency_stop_reason,
        mt5_connected=mt5_client.is_connected(),
    )


@router.get("/account", response_model=AccountInfo)
def get_account(mt5_client: MT5Client = Depends(get_mt5_client)) -> AccountInfo:
    try:
        return mt5_client.get_account_info()
    except MT5Error as exc:
        logger.warning("monitoring_account_unavailable", extra={"error": str(exc)})
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"MT5 account unavailable: {exc}",
        ) from exc


@router.get("/positions", response_model=list[PositionInfo])
def get_positions(
    symbol: str | None = None,
    mt5_client: MT5Client = Depends(get_mt5_client),
) -> list[PositionInfo]:
    try:
        return mt5_client.get_positions(symbol=symbol)
    except MT5Error as exc:
        logger.warning("monitoring_positions_unavailable", extra={"error": str(exc)})
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"MT5 positions unavailable: {exc}",
        ) from exc


@router.get("/performance", response_model=PerformanceSummary)
def get_performance(
    symbol: str | None = None,
    learning_repo: LearningRepository = Depends(get_learning_repo),
) -> PerformanceSummary:
    outcomes = learning_repo.list_outcomes(symbol=symbol)
    return OutcomeAnalyzer.compute_performance(outcomes)


@router.get("/trades", response_model=list[TradeOutcomeResponse])
def get_trades(
    symbol: str | None = None,
    limit: int = 50,
    learning_repo: LearningRepository = Depends(get_learning_repo),
) -> list[TradeOutcomeResponse]:
    outcomes = learning_repo.list_outcomes(symbol=symbol, limit=limit)
    return [TradeOutcomeResponse.model_validate(o) for o in outcomes]


@router.get("/decisions", response_model=list[TradingDecisionResponse])
def get_decisions(
    symbol: str | None = None,
    limit: int = 50,
    settings: Settings = Depends(get_settings),
    strategy_repo: StrategyRepository = Depends(get_strategy_repo),
) -> list[TradingDecisionResponse]:
    target = symbol or settings.trading_symbol
    records = strategy_repo.list_decisions(target, limit=limit)
    return [TradingDecisionResponse.model_validate(r) for r in records]


@router.get("/models", response_model=list[MLModelResponse])
def get_models(
    model_name: str = "eurusd_swing",
    ml_repo: MLRegistryRepository = Depends(get_ml_repo),
) -> list[MLModelResponse]:
    records = ml_repo.list_models(model_name)
    return [MLModelResponse.model_validate(m) for m in records]


@router.get("/risk-events", response_model=list[RiskEventResponse])
def get_risk_events(
    symbol: str | None = None,
    limit: int = 50,
    risk_repo: RiskRepository = Depends(get_risk_repo),
) -> list[RiskEventResponse]:
    records = risk_repo.list_events(symbol=symbol, limit=limit)
    return [RiskEventResponse.model_validate(e) for e in records]


@router.post(
    "/emergency-stop",
    response_model=EmergencyStopResponse,
    dependencies=[Depends(require_admin_api_key)],
)
def trigger_emergency_stop(
    payload: EmergencyStopRequest,
    risk_state: RiskState = Depends(get_risk_state),
    risk_repo: RiskRepository = Depends(get_risk_repo),
) -> EmergencyStopResponse:
    risk_state.emergency_stop_active = True
    risk_state.emergency_stop_reason = payload.reason
    risk_repo.record_event(
        symbol="SYSTEM",
        event_type=RiskEventType.EMERGENCY_STOP,
        reason=payload.reason,
    )
    logger.critical("api_emergency_stop_triggered", extra={"reason": payload.reason})
    return EmergencyStopResponse(
        emergency_stop_active=True,
        reason=payload.reason,
    )


@router.post(
    "/emergency-stop/clear",
    response_model=EmergencyStopResponse,
    dependencies=[Depends(require_admin_api_key)],
)
def clear_emergency_stop(
    risk_state: RiskState = Depends(get_risk_state),
) -> EmergencyStopResponse:
    risk_state.emergency_stop_active = False
    risk_state.emergency_stop_reason = None
    logger.warning("api_emergency_stop_cleared")
    return EmergencyStopResponse(emergency_stop_active=False, reason=None)
