from typing import Any

from pydantic import BaseModel, ConfigDict

from app.core.logging import get_logger
from app.learning.models import TradeAnalysisRecord, TradeOutcomeRecord
from app.learning.repository import LearningRepository

logger = get_logger(__name__)


class PerformanceSummary(BaseModel):
    """Aggregate strategy and execution performance metrics."""

    model_config = ConfigDict(frozen=True)

    total_trades: int
    wins: int
    losses: int
    win_rate: float
    profit_factor: float
    expectancy: float
    avg_r_multiple: float
    total_net_pnl: float
    max_drawdown: float
    regime_win_rates: dict[str, float]


class OutcomeAnalyzer:
    """Analyzes both winning and losing trades and computes portfolio metrics."""

    def __init__(self, repository: LearningRepository) -> None:
        self._repo = repository

    def analyze_outcome(
        self,
        outcome: TradeOutcomeRecord,
        *,
        feature_snapshot: dict[str, Any] | None = None,
    ) -> TradeAnalysisRecord:
        snap = feature_snapshot or {}
        session = str(snap.get("session", "UNKNOWN"))
        followed_rules = (
            outcome.stop_loss > 0
            and outcome.take_profit > 0
            and abs(outcome.slippage_points) <= 25.0
        )

        notes = {
            "exit_reason": outcome.exit_reason,
            "cost_drag": round(outcome.commission + outcome.swap, 4),
            "slippage_points": outcome.slippage_points,
            "holding_minutes": outcome.holding_minutes,
            "rsi_14": snap.get("rsi_14"),
            "adx_14": snap.get("adx_14"),
        }
        return self._repo.upsert_analysis(
            {
                "decision_id": outcome.decision_id,
                "outcome_id": outcome.id,
                "is_win": outcome.is_win,
                "r_multiple": outcome.r_multiple,
                "followed_rules": followed_rules,
                "regime": outcome.h4_regime,
                "session": session,
                "notes_json": notes,
            }
        )

    @staticmethod
    def compute_performance(outcomes: list[TradeOutcomeRecord]) -> PerformanceSummary:
        if not outcomes:
            return PerformanceSummary(
                total_trades=0,
                wins=0,
                losses=0,
                win_rate=0.0,
                profit_factor=0.0,
                expectancy=0.0,
                avg_r_multiple=0.0,
                total_net_pnl=0.0,
                max_drawdown=0.0,
                regime_win_rates={},
            )

        total = len(outcomes)
        wins = sum(1 for o in outcomes if o.is_win)
        losses = total - wins
        gross_profit = sum(o.net_pnl for o in outcomes if o.net_pnl > 0)
        gross_loss = abs(sum(o.net_pnl for o in outcomes if o.net_pnl < 0))
        profit_factor = (
            gross_profit / gross_loss
            if gross_loss > 0
            else (float("inf") if gross_profit > 0 else 0.0)
        )
        total_net_pnl = sum(o.net_pnl for o in outcomes)
        expectancy = total_net_pnl / total
        avg_r = sum(o.r_multiple for o in outcomes) / total

        cumulative = 0.0
        peak = 0.0
        max_dd = 0.0
        for o in outcomes:
            cumulative += o.net_pnl
            if cumulative > peak:
                peak = cumulative
            dd = peak - cumulative
            if dd > max_dd:
                max_dd = dd

        regime_counts: dict[str, list[bool]] = {}
        for o in outcomes:
            regime_counts.setdefault(o.h4_regime, []).append(o.is_win)
        regime_win_rates = {
            reg: round(sum(1 for w in flags if w) / len(flags), 4)
            for reg, flags in regime_counts.items()
        }

        summary = PerformanceSummary(
            total_trades=total,
            wins=wins,
            losses=losses,
            win_rate=round(wins / total, 4),
            profit_factor=round(profit_factor, 4) if profit_factor != float("inf") else 999.0,
            expectancy=round(expectancy, 4),
            avg_r_multiple=round(avg_r, 4),
            total_net_pnl=round(total_net_pnl, 4),
            max_drawdown=round(max_dd, 4),
            regime_win_rates=regime_win_rates,
        )
        logger.info(
            "performance_summary_computed",
            extra={
                "total_trades": total,
                "win_rate": summary.win_rate,
                "expectancy": summary.expectancy,
            },
        )
        return summary
