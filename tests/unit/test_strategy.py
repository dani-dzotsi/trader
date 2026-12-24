from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from app.features.regime import MarketRegime
from app.mt5.schemas import Timeframe
from app.strategies.base import SignalDirection, StrategyContext
from app.strategies.trend_following import TrendFollowingConfig, TrendFollowingH4H1Strategy


def _make_context(
    *,
    h4_regime: MarketRegime = MarketRegime.TRENDING_UP,
    ema_20: float = 1.0860,
    ema_50: float = 1.0840,
    macd_hist: float = 0.0003,
    rsi_14: float = 55.0,
    atr_14: float = 0.0010,
) -> StrategyContext:
    return StrategyContext(
        symbol="EURUSD",
        timeframe=Timeframe.H1,
        timestamp_utc=datetime(2026, 12, 24, 14, 0, tzinfo=UTC),
        close_price=1.0870,
        h4_regime=h4_regime,
        h1_features={
            "ema_20": ema_20,
            "ema_50": ema_50,
            "macd_hist": macd_hist,
            "rsi_14": rsi_14,
            "atr_14": atr_14,
        },
    )


def test_trend_following_config_validation() -> None:
    with pytest.raises(ValidationError):
        TrendFollowingConfig(sl_atr_multiplier=2.0, tp_atr_multiplier=1.5)

    with pytest.raises(ValidationError):
        TrendFollowingConfig(rsi_buy_min=70.0, rsi_buy_max=60.0)


def test_strategy_emits_buy_sell_and_hold() -> None:
    strategy = TrendFollowingH4H1Strategy(
        TrendFollowingConfig(sl_atr_multiplier=2.0, tp_atr_multiplier=4.0)
    )

    buy_sig = strategy.evaluate(_make_context(h4_regime=MarketRegime.TRENDING_UP))
    assert buy_sig.direction == SignalDirection.BUY
    assert buy_sig.entry_price == 1.0870
    assert buy_sig.stop_loss == pytest.approx(1.0850)
    assert buy_sig.take_profit == pytest.approx(1.0910)

    sell_sig = strategy.evaluate(
        _make_context(
            h4_regime=MarketRegime.TRENDING_DOWN,
            ema_20=1.0830,
            ema_50=1.0850,
            macd_hist=-0.0003,
            rsi_14=45.0,
        )
    )
    assert sell_sig.direction == SignalDirection.SELL
    assert sell_sig.stop_loss == pytest.approx(1.0890)
    assert sell_sig.take_profit == pytest.approx(1.0830)

    hold_ranging = strategy.evaluate(_make_context(h4_regime=MarketRegime.RANGING))
    assert hold_ranging.direction == SignalDirection.HOLD
    assert hold_ranging.entry_price is None

    hold_overbought = strategy.evaluate(
        _make_context(h4_regime=MarketRegime.TRENDING_UP, rsi_14=75.0)
    )
    assert hold_overbought.direction == SignalDirection.HOLD
