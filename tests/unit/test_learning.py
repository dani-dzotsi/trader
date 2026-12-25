from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

import pytest

from app.learning.analyzer import OutcomeAnalyzer
from app.learning.dataset import DatasetBuilder, label_tp_before_sl
from app.learning.models import ExitReason, TradeAnalysisRecord, TradeOutcomeRecord
from app.learning.observer import ClosedTradeInput, TradeObserver
from app.learning.repository import LearningRepository
from app.mt5.schemas import CandleBar, Timeframe
from app.strategies.models import TradingDecisionRecord


class _InMemoryLearningRepo(LearningRepository):
    def __init__(self) -> None:
        self.outcomes: dict[str, TradeOutcomeRecord] = {}
        self.analyses: dict[str, TradeAnalysisRecord] = {}

    def upsert_outcome(self, values: dict[str, Any]) -> TradeOutcomeRecord:
        if values["decision_id"] not in self.outcomes:
            self.outcomes[values["decision_id"]] = TradeOutcomeRecord(
                id=len(self.outcomes) + 1,
                **values,
            )
        return self.outcomes[values["decision_id"]]

    def upsert_analysis(self, values: dict[str, Any]) -> TradeAnalysisRecord:
        if values["decision_id"] not in self.analyses:
            self.analyses[values["decision_id"]] = TradeAnalysisRecord(
                id=len(self.analyses) + 1,
                **values,
            )
        return self.analyses[values["decision_id"]]


def test_trade_observer_computes_win_and_loss_metrics() -> None:
    repo = _InMemoryLearningRepo()
    observer = TradeObserver(repo)
    t0 = datetime(2026, 12, 24, 10, 0, tzinfo=UTC)

    # 1 lot, 30 pip SL ($300 initial risk), +$593 net -> ~1.9767R
    win = observer.record_closed_trade(
        ClosedTradeInput(
            decision_id="d-win",
            symbol="EURUSD",
            side="BUY",
            volume=1.0,
            planned_entry=1.08500,
            actual_entry=1.08502,
            actual_exit=1.09100,
            stop_loss=1.08200,
            take_profit=1.09100,
            gross_pnl=600.0,
            commission=-7.0,
            swap=0.0,
            opened_at=t0,
            closed_at=t0 + timedelta(hours=3),
            h4_regime="TRENDING_UP",
            strategy_name="trend_following_h4_h1",
            strategy_version="v1.0",
        )
    )
    assert win.is_win is True
    assert win.exit_reason == ExitReason.TP_HIT.value
    assert win.net_pnl == pytest.approx(593.0)
    assert win.slippage_points == pytest.approx(2.0)
    assert win.r_multiple == pytest.approx(593.0 / 300.0, rel=1e-3)
    assert win.holding_minutes == 180

    loss = observer.record_closed_trade(
        ClosedTradeInput(
            decision_id="d-loss",
            symbol="EURUSD",
            side="BUY",
            volume=1.0,
            planned_entry=1.08500,
            actual_entry=1.08500,
            actual_exit=1.08200,
            stop_loss=1.08200,
            take_profit=1.09100,
            gross_pnl=-300.0,
            commission=-7.0,
            swap=0.0,
            opened_at=t0,
            closed_at=t0 + timedelta(hours=1),
            h4_regime="RANGING",
            strategy_name="trend_following_h4_h1",
            strategy_version="v1.0",
        )
    )
    assert loss.is_win is False
    assert loss.exit_reason == ExitReason.SL_HIT.value

    summary = OutcomeAnalyzer.compute_performance([win, loss])
    assert summary.total_trades == 2
    assert summary.win_rate == 0.5
    assert summary.profit_factor == pytest.approx(593.0 / 307.0, rel=1e-3)
    assert summary.max_drawdown == pytest.approx(307.0)
    assert summary.regime_win_rates == {"TRENDING_UP": 1.0, "RANGING": 0.0}


def test_barrier_labeling_and_chronological_dataset() -> None:
    t0 = datetime(2026, 12, 24, 10, 0, tzinfo=UTC)
    dec_buy_tp = TradingDecisionRecord(
        id=1,
        decision_id="dec-tp",
        timestamp_utc=t0,
        symbol="EURUSD",
        timeframe="H1",
        strategy_name="trend_following_h4_h1",
        strategy_version="v1.0",
        direction="BUY",
        outcome="CANDIDATE",
        entry_price=Decimal("1.0850"),
        stop_loss=Decimal("1.0820"),
        take_profit=Decimal("1.0910"),
        h4_regime="TRENDING_UP",
        reason="ok",
        feature_snapshot={"rsi_14": 55.0, "adx_14": 30.0},
    )
    dec_buy_tie = TradingDecisionRecord(
        id=2,
        decision_id="dec-tie",
        timestamp_utc=t0 + timedelta(hours=1),
        symbol="EURUSD",
        timeframe="H1",
        strategy_name="trend_following_h4_h1",
        strategy_version="v1.0",
        direction="BUY",
        outcome="CANDIDATE",
        entry_price=Decimal("1.0850"),
        stop_loss=Decimal("1.0820"),
        take_profit=Decimal("1.0910"),
        h4_regime="TRENDING_UP",
        reason="ok",
        feature_snapshot={"rsi_14": 52.0, "adx_14": 28.0},
    )

    candles = [
        CandleBar(
            symbol="EURUSD",
            timeframe=Timeframe.H1,
            timestamp_utc=t0 + timedelta(hours=1),
            open=1.0855,
            high=1.0915,  # TP hit for dec_buy_tp
            low=1.0840,
            close=1.0900,
            tick_volume=100,
            spread=12,
        ),
        CandleBar(
            symbol="EURUSD",
            timeframe=Timeframe.H1,
            timestamp_utc=t0 + timedelta(hours=2),
            open=1.0860,
            high=1.0920,  # Both TP and SL hit in same bar -> conservative 0
            low=1.0810,
            close=1.0830,
            tick_volume=120,
            spread=12,
        ),
    ]

    assert label_tp_before_sl(dec_buy_tp, candles) == 1
    assert label_tp_before_sl(dec_buy_tie, candles) == 0

    df = DatasetBuilder().build_barrier_dataset([dec_buy_tie, dec_buy_tp], candles)
    assert list(df["decision_id"]) == ["dec-tp", "dec-tie"]
    assert list(df["target_win"]) == [1, 0]
    assert "feat_rsi_14" in df.columns
