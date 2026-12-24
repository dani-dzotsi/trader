from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field


class RiskLimitsConfig(BaseModel):
    """Hard risk management limits (independent of strategy and ML)."""

    model_config = ConfigDict(frozen=True)

    max_risk_per_trade: float = Field(default=0.005, gt=0.0, le=0.05)
    max_daily_loss: float = Field(default=0.02, gt=0.0, le=0.20)
    max_drawdown: float = Field(default=0.05, gt=0.0, le=0.50)
    max_open_positions: int = Field(default=1, ge=1)
    max_positions_per_symbol: int = Field(default=1, ge=1)
    max_spread_points: int = Field(default=30, ge=1)
    max_tick_age_seconds: int = Field(default=60, ge=1)


class RiskEventType(StrEnum):
    """Risk engine decision and circuit-breaker event types."""

    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    EMERGENCY_STOP = "EMERGENCY_STOP"
    CIRCUIT_BREAKER = "CIRCUIT_BREAKER"


class RiskEvaluationResult(BaseModel):
    """Outcome of independent risk authorization."""

    model_config = ConfigDict(frozen=True)

    approved: bool
    event_type: RiskEventType
    reason: str
    calculated_volume: float | None = None
    checks_passed: list[str] = Field(default_factory=list)
    checks_failed: list[str] = Field(default_factory=list)
