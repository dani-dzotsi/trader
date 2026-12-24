from pydantic import BaseModel, ConfigDict

from app.core.logging import get_logger
from app.execution.manager import ExecutionManager
from app.features.regime import MarketRegime
from app.mt5.schemas import OrderRequest, OrderSide, Timeframe
from app.risk.engine import RiskEngine
from app.strategies.base import DecisionOutcome, SignalDirection, StrategySignal
from app.strategies.repository import StrategyRepository
from app.strategies.service import StrategyEvaluationService

logger = get_logger(__name__)


class TradingPipelineResult(BaseModel):
    """Summary of one end-to-end strategy -> risk -> execution cycle."""

    model_config = ConfigDict(frozen=True)

    decision_id: str
    direction: str
    outcome: str
    risk_approved: bool
    order_status: str | None = None
    reason: str


class TradingPipelineService:
    """Orchestrates Strategy -> Independent Risk Engine -> Execution Manager."""

    def __init__(
        self,
        strategy_service: StrategyEvaluationService,
        strategy_repo: StrategyRepository,
        risk_engine: RiskEngine,
        execution_manager: ExecutionManager,
    ) -> None:
        self._strategy_service = strategy_service
        self._strategy_repo = strategy_repo
        self._risk = risk_engine
        self._execution = execution_manager

    def run_cycle(
        self,
        symbol: str,
        *,
        explicit_authorization: bool = False,
    ) -> TradingPipelineResult | None:
        """Evaluate latest market state, authorize via RiskEngine, and execute if approved."""
        decision = self._strategy_service.evaluate_latest(symbol)
        if decision is None:
            logger.warning("pipeline_cycle_skipped_missing_data", extra={"symbol": symbol})
            return None

        if decision.direction == SignalDirection.HOLD.value:
            return TradingPipelineResult(
                decision_id=decision.decision_id,
                direction=decision.direction,
                outcome=decision.outcome,
                risk_approved=False,
                reason=decision.reason,
            )

        signal = StrategySignal(
            decision_id=decision.decision_id,
            symbol=decision.symbol,
            timeframe=Timeframe(decision.timeframe),
            timestamp_utc=decision.timestamp_utc,
            strategy_name=decision.strategy_name,
            strategy_version=decision.strategy_version,
            direction=SignalDirection(decision.direction),
            entry_price=float(decision.entry_price) if decision.entry_price else None,
            stop_loss=float(decision.stop_loss) if decision.stop_loss else None,
            take_profit=float(decision.take_profit) if decision.take_profit else None,
            h4_regime=MarketRegime(decision.h4_regime),
            reason=decision.reason,
            feature_snapshot=decision.feature_snapshot,
        )

        risk_result = self._risk.evaluate_candidate(signal)
        if not risk_result.approved or risk_result.calculated_volume is None:
            self._strategy_repo.update_decision_outcome(
                decision.decision_id,
                DecisionOutcome.REJECTED,
                reason=risk_result.reason,
            )
            return TradingPipelineResult(
                decision_id=decision.decision_id,
                direction=decision.direction,
                outcome=DecisionOutcome.REJECTED.value,
                risk_approved=False,
                reason=risk_result.reason,
            )

        self._strategy_repo.update_decision_outcome(
            decision.decision_id,
            DecisionOutcome.ACCEPTED,
        )

        order_request = OrderRequest(
            idempotency_key=decision.decision_id,
            symbol=decision.symbol,
            side=OrderSide(decision.direction),
            volume=risk_result.calculated_volume,
            price=float(decision.entry_price),
            stop_loss=float(decision.stop_loss),
            take_profit=float(decision.take_profit),
        )
        order = self._execution.submit_demo_order(
            order_request,
            explicit_authorization=explicit_authorization,
        )
        return TradingPipelineResult(
            decision_id=decision.decision_id,
            direction=decision.direction,
            outcome=DecisionOutcome.ACCEPTED.value,
            risk_approved=True,
            order_status=order.status,
            reason="Authorized and submitted to execution manager",
        )
