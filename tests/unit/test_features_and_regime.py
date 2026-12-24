from datetime import UTC, datetime, timedelta

import pandas as pd

from app.features.indicators import classify_session, compute_features
from app.features.pipeline import detect_candle_gaps
from app.features.regime import MarketRegime, MarketRegimeClassifier
from app.mt5.schemas import CandleBar, Timeframe


def _make_trending_candles(count: int = 80, step_price: float = 0.0005) -> list[CandleBar]:
    base = datetime(2026, 12, 1, 0, 0, tzinfo=UTC)
    bars: list[CandleBar] = []
    for idx in range(count):
        open_p = round(1.0800 + idx * step_price, 5)
        close_p = round(open_p + step_price * 0.8, 5)
        high_p = round(max(open_p, close_p) + 0.0004, 5)
        low_p = round(min(open_p, close_p) - 0.0003, 5)
        bars.append(
            CandleBar(
                symbol="EURUSD",
                timeframe=Timeframe.H1,
                timestamp_utc=base + timedelta(hours=idx),
                open=open_p,
                high=high_p,
                low=low_p,
                close=close_p,
                tick_volume=100 + idx,
                spread=12,
            )
        )
    return bars


def test_compute_features_is_causal_and_leakage_free() -> None:
    candles = _make_trending_candles(count=80)
    prefix_df = compute_features(candles[:60])
    full_df = compute_features(candles)

    assert not prefix_df.empty
    last_prefix_ts = prefix_df.iloc[-1]["timestamp_utc"]
    matching_row = full_df[full_df["timestamp_utc"] == last_prefix_ts].iloc[0]

    for col in ["ema_20", "ema_50", "rsi_14", "macd", "atr_14", "adx_14"]:
        assert float(prefix_df.iloc[-1][col]) == float(matching_row[col])


def test_session_classification() -> None:
    assert classify_session(datetime(2026, 12, 24, 3, 0, tzinfo=UTC)) == "ASIAN"
    assert classify_session(datetime(2026, 12, 24, 9, 0, tzinfo=UTC)) == "LONDON"
    assert classify_session(datetime(2026, 12, 24, 14, 0, tzinfo=UTC)) == "OVERLAP"
    assert classify_session(datetime(2026, 12, 24, 18, 0, tzinfo=UTC)) == "NEW_YORK"


def test_regime_classifier_outputs_all_regimes() -> None:
    classifier = MarketRegimeClassifier(adx_trend_threshold=25.0, high_volatility_atr_pct=0.0035)
    ts = datetime(2026, 12, 24, 10, 0, tzinfo=UTC)

    high_vol = pd.Series(
        {
            "symbol": "EURUSD",
            "timeframe": "H1",
            "timestamp_utc": ts,
            "adx_14": 32.0,
            "atr_pct": 0.0050,
            "ema_20": 1.090,
            "ema_50": 1.085,
        }
    )
    trend_up = high_vol.copy()
    trend_up["atr_pct"] = 0.0010

    trend_down = trend_up.copy()
    trend_down["ema_20"] = 1.080

    ranging = trend_up.copy()
    ranging["adx_14"] = 15.0

    assert classifier.classify_row(high_vol).regime == MarketRegime.HIGH_VOLATILITY
    assert classifier.classify_row(trend_up).regime == MarketRegime.TRENDING_UP
    assert classifier.classify_row(trend_down).regime == MarketRegime.TRENDING_DOWN
    assert classifier.classify_row(ranging).regime == MarketRegime.RANGING


def test_detect_candle_gaps_flags_weekday_and_ignores_weekend() -> None:
    # Friday 21:00 UTC -> Sunday 22:00 UTC (49h Forex weekend close) should be ignored
    fri = CandleBar(
        symbol="EURUSD",
        timeframe=Timeframe.H1,
        timestamp_utc=datetime(2026, 12, 18, 21, 0, tzinfo=UTC),
        open=1.085,
        high=1.086,
        low=1.084,
        close=1.0855,
        tick_volume=100,
        spread=12,
    )
    sun = fri.model_copy(update={"timestamp_utc": datetime(2026, 12, 20, 22, 0, tzinfo=UTC)})
    tue_gap = fri.model_copy(update={"timestamp_utc": datetime(2026, 12, 22, 5, 0, tzinfo=UTC)})

    gaps = detect_candle_gaps([fri, sun, tue_gap], Timeframe.H1)
    assert len(gaps) == 1
    assert gaps[0] == (sun.timestamp_utc, tue_gap.timestamp_utc)
