from datetime import datetime

from pydantic import BaseModel, ConfigDict


class SystemStatusResponse(BaseModel):
    model_config = ConfigDict(frozen=True)

    application: str
    environment: str
    trading_mode: str
    trading_enabled: bool
    trading_symbol: str
    emergency_stop_active: bool
    emergency_stop_reason: str | None = None
    mt5_connected: bool


class EmergencyStopRequest(BaseModel):
    reason: str = "Manual emergency stop from monitoring dashboard"


class EmergencyStopResponse(BaseModel):
    model_config = ConfigDict(frozen=True)

    emergency_stop_active: bool
    reason: str | None = None


class TradeOutcomeResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    decision_id: str
    symbol: str
    side: str
    volume: float
    net_pnl: float
    r_multiple: float
    exit_reason: str
    is_win: bool
    h4_regime: str
    closed_at: datetime


class TradingDecisionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    decision_id: str
    timestamp_utc: datetime
    symbol: str
    timeframe: str
    strategy_name: str
    strategy_version: str
    direction: str
    outcome: str
    h4_regime: str
    reason: str


class MLModelResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    model_name: str
    version: str
    model_type: str
    status: str
    net_expectancy: float
    brier_score: float
    roc_auc: float
    win_rate: float
    promoted_at: datetime | None = None


class RiskEventResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    decision_id: str | None = None
    symbol: str
    event_type: str
    reason: str
    account_equity: float | None = None
    spread_points: int | None = None
    created_at: datetime
