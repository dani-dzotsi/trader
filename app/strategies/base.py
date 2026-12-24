from datetime import datetime
from enum import StrEnum
from typing import Any, Protocol
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field

from app.features.regime import MarketRegime
from app.mt5.schemas import Timeframe


class SignalDirection(StrEnum):
    """Strategy output direction."""

    BUY = "BUY"
    SELL = "SELL"
    HOLD = "HOLD"


class DecisionOutcome(StrEnum):
    """Lifecycle outcome of a strategy decision."""

    CANDIDATE = "CANDIDATE"
    HOLD = "HOLD"
    ACCEPTED = "ACCEPTED"
    REJECTED = "REJECTED"


class StrategyContext(BaseModel):
    """Immutable market & feature context passed to a strategy."""

    model_config = ConfigDict(frozen=True)

    symbol: str
    timeframe: Timeframe
    timestamp_utc: datetime
    close_price: float
    h4_regime: MarketRegime
    h1_features: dict[str, Any]


class StrategySignal(BaseModel):
    """Normalized strategy evaluation output."""

    model_config = ConfigDict(frozen=True)

    decision_id: str = Field(default_factory=lambda: str(uuid4()))
    symbol: str
    timeframe: Timeframe
    timestamp_utc: datetime
    strategy_name: str
    strategy_version: str
    direction: SignalDirection
    entry_price: float | None = None
    stop_loss: float | None = None
    take_profit: float | None = None
    h4_regime: MarketRegime
    reason: str
    feature_snapshot: dict[str, Any]


class TradingStrategy(Protocol):
    """Interface for pluggable trading strategies."""

    name: str
    version: str

    def evaluate(self, context: StrategyContext) -> StrategySignal: ...
