import pandas as pd

from app.core.logging import get_logger
from app.learning.models import TradeOutcomeRecord
from app.mt5.schemas import CandleBar
from app.strategies.models import TradingDecisionRecord

logger = get_logger(__name__)


def label_tp_before_sl(
    decision: TradingDecisionRecord,
    candles: list[CandleBar],
    *,
    max_horizon_bars: int = 48,
) -> int | None:
    """Chronologically label whether TP is reached before SL (conservative on same-bar ties)."""
    if decision.stop_loss is None or decision.take_profit is None:
        return None
    sl = float(decision.stop_loss)
    tp = float(decision.take_profit)
    direction = decision.direction.upper()
    if direction not in {"BUY", "SELL"}:
        return None

    future = [c for c in candles if c.timestamp_utc > decision.timestamp_utc][:max_horizon_bars]
    for bar in future:
        if direction == "BUY":
            hit_sl = bar.low <= sl
            hit_tp = bar.high >= tp
        else:
            hit_sl = bar.high >= sl
            hit_tp = bar.low <= tp

        if hit_sl and hit_tp:
            return 0  # Conservative tie-break: assume stop hit first
        if hit_sl:
            return 0
        if hit_tp:
            return 1

    return None


class DatasetBuilder:
    """Constructs leakage-safe chronological ML datasets from decisions and outcomes."""

    @staticmethod
    def _decision_to_row(
        decision: TradingDecisionRecord,
        *,
        target_win: int,
        r_multiple: float | None = None,
    ) -> dict[str, object]:
        row: dict[str, object] = {
            "decision_id": decision.decision_id,
            "timestamp_utc": decision.timestamp_utc,
            "symbol": decision.symbol,
            "direction": decision.direction,
            "h4_regime": decision.h4_regime,
            "target_win": target_win,
        }
        if r_multiple is not None:
            row["r_multiple"] = r_multiple
        for key, val in decision.feature_snapshot.items():
            row[f"feat_{key}"] = val
        return row

    def build_realized_dataset(
        self,
        decisions: list[TradingDecisionRecord],
        outcomes: list[TradeOutcomeRecord],
    ) -> pd.DataFrame:
        """Join executed decisions with realized trade_outcomes chronologically."""
        outcome_map = {o.decision_id: o for o in outcomes}
        rows: list[dict[str, object]] = []

        for dec in sorted(decisions, key=lambda d: d.timestamp_utc):
            outcome = outcome_map.get(dec.decision_id)
            if outcome is None:
                continue
            rows.append(
                self._decision_to_row(
                    dec,
                    target_win=1 if outcome.is_win else 0,
                    r_multiple=outcome.r_multiple,
                )
            )

        df = pd.DataFrame(rows)
        logger.info("realized_dataset_built", extra={"rows": len(df)})
        return df

    def build_barrier_dataset(
        self,
        decisions: list[TradingDecisionRecord],
        candles: list[CandleBar],
        *,
        max_horizon_bars: int = 48,
    ) -> pd.DataFrame:
        """Label directional decisions chronologically using TP-before-SL candle barrier."""
        ordered_candles = sorted(candles, key=lambda c: c.timestamp_utc)
        rows: list[dict[str, object]] = []

        for dec in sorted(decisions, key=lambda d: d.timestamp_utc):
            label = label_tp_before_sl(
                dec,
                ordered_candles,
                max_horizon_bars=max_horizon_bars,
            )
            if label is None:
                continue
            rows.append(self._decision_to_row(dec, target_win=label))

        df = pd.DataFrame(rows)
        logger.info("barrier_dataset_built", extra={"rows": len(df)})
        return df
