from datetime import datetime

from pydantic import BaseModel, ConfigDict

from app.core.logging import get_logger
from app.learning.models import ExitReason, TradeOutcomeRecord
from app.learning.repository import LearningRepository

logger = get_logger(__name__)


class ClosedTradeInput(BaseModel):
    """Normalized closed trade payload for outcome calculation."""

    model_config = ConfigDict(frozen=True)

    decision_id: str
    order_id: int | None = None
    symbol: str
    side: str
    volume: float
    planned_entry: float
    actual_entry: float
    actual_exit: float
    stop_loss: float
    take_profit: float
    gross_pnl: float
    commission: float = 0.0
    swap: float = 0.0
    opened_at: datetime
    closed_at: datetime
    h4_regime: str
    strategy_name: str
    strategy_version: str
    point_size: float = 0.00001
    contract_size: float = 100000.0
    exit_reason: ExitReason | None = None


def _infer_exit_reason(trade: ClosedTradeInput) -> ExitReason:
    if trade.exit_reason is not None:
        return trade.exit_reason
    tolerance = trade.point_size * 5.0
    if abs(trade.actual_exit - trade.take_profit) <= tolerance:
        return ExitReason.TP_HIT
    if abs(trade.actual_exit - trade.stop_loss) <= tolerance:
        return ExitReason.SL_HIT
    return ExitReason.MANUAL


class TradeObserver:
    """Computes realized trade metrics and persists trade_outcomes."""

    def __init__(self, repository: LearningRepository) -> None:
        self._repo = repository

    def record_closed_trade(self, trade: ClosedTradeInput) -> TradeOutcomeRecord:
        net_pnl = trade.gross_pnl + trade.commission + trade.swap
        slippage_points = (
            (trade.actual_entry - trade.planned_entry) / trade.point_size
            if trade.side.upper() == "BUY"
            else (trade.planned_entry - trade.actual_entry) / trade.point_size
        )

        risk_distance = abs(trade.planned_entry - trade.stop_loss)
        initial_risk_amount = risk_distance * trade.volume * trade.contract_size
        r_multiple = net_pnl / initial_risk_amount if initial_risk_amount > 0 else 0.0

        holding_minutes = max(
            0,
            int((trade.closed_at - trade.opened_at).total_seconds() // 60),
        )
        exit_reason = _infer_exit_reason(trade)
        is_win = net_pnl > 0.0

        values = {
            "decision_id": trade.decision_id,
            "order_id": trade.order_id,
            "symbol": trade.symbol,
            "side": trade.side.upper(),
            "volume": trade.volume,
            "planned_entry": trade.planned_entry,
            "actual_entry": trade.actual_entry,
            "actual_exit": trade.actual_exit,
            "stop_loss": trade.stop_loss,
            "take_profit": trade.take_profit,
            "gross_pnl": trade.gross_pnl,
            "commission": trade.commission,
            "swap": trade.swap,
            "net_pnl": net_pnl,
            "slippage_points": round(slippage_points, 2),
            "r_multiple": round(r_multiple, 4),
            "holding_minutes": holding_minutes,
            "exit_reason": exit_reason.value,
            "is_win": is_win,
            "h4_regime": trade.h4_regime,
            "strategy_name": trade.strategy_name,
            "strategy_version": trade.strategy_version,
            "opened_at": trade.opened_at,
            "closed_at": trade.closed_at,
        }
        logger.info(
            "trade_outcome_computed",
            extra={
                "decision_id": trade.decision_id,
                "net_pnl": round(net_pnl, 2),
                "r_multiple": round(r_multiple, 3),
                "exit_reason": exit_reason.value,
            },
        )
        return self._repo.upsert_outcome(values)
