from datetime import UTC, datetime

import numpy as np
import pandas as pd

from app.core.logging import get_logger
from app.mt5.schemas import CandleBar

logger = get_logger(__name__)

MIN_WARMUP_BARS = 50


def classify_session(timestamp_utc: datetime) -> str:
    """Classify UTC timestamp into major Forex trading sessions."""
    ts = timestamp_utc if timestamp_utc.tzinfo is not None else timestamp_utc.replace(tzinfo=UTC)
    hour = ts.astimezone(UTC).hour
    if 12 <= hour < 16:
        return "OVERLAP"
    if 7 <= hour < 12:
        return "LONDON"
    if 16 <= hour < 21:
        return "NEW_YORK"
    return "ASIAN"


def _compute_rsi(close: pd.Series, period: int = 14) -> pd.Series:
    delta = close.diff()
    gain = delta.clip(lower=0.0)
    loss = (-delta).clip(lower=0.0)
    avg_gain = gain.ewm(alpha=1.0 / period, adjust=False, min_periods=period).mean()
    avg_loss = loss.ewm(alpha=1.0 / period, adjust=False, min_periods=period).mean()
    rs = avg_gain / avg_loss.replace(0.0, np.nan)
    rsi = 100.0 - (100.0 / (1.0 + rs))
    # When avg_loss is 0 and avg_gain > 0, RSI is 100; when both 0, 50
    rsi = rsi.where(avg_loss != 0.0, np.where(avg_gain > 0.0, 100.0, 50.0))
    return rsi


def _compute_atr(
    high: pd.Series,
    low: pd.Series,
    close: pd.Series,
    period: int = 14,
) -> pd.Series:
    prev_close = close.shift(1)
    tr = pd.concat(
        [
            high - low,
            (high - prev_close).abs(),
            (low - prev_close).abs(),
        ],
        axis=1,
    ).max(axis=1)
    return tr.ewm(alpha=1.0 / period, adjust=False, min_periods=period).mean()


def _compute_adx(
    high: pd.Series,
    low: pd.Series,
    close: pd.Series,
    period: int = 14,
) -> pd.Series:
    up_move = high.diff()
    down_move = -low.diff()

    plus_dm = pd.Series(
        np.where((up_move > down_move) & (up_move > 0.0), up_move, 0.0),
        index=high.index,
    )
    minus_dm = pd.Series(
        np.where((down_move > up_move) & (down_move > 0.0), down_move, 0.0),
        index=high.index,
    )

    atr = _compute_atr(high, low, close, period=period)
    plus_di = 100.0 * (
        plus_dm.ewm(alpha=1.0 / period, adjust=False, min_periods=period).mean()
        / atr.replace(0.0, np.nan)
    )
    minus_di = 100.0 * (
        minus_dm.ewm(alpha=1.0 / period, adjust=False, min_periods=period).mean()
        / atr.replace(0.0, np.nan)
    )
    di_sum = (plus_di + minus_di).replace(0.0, np.nan)
    dx = 100.0 * (plus_di - minus_di).abs() / di_sum
    dx = dx.fillna(0.0)
    return dx.ewm(alpha=1.0 / period, adjust=False, min_periods=period).mean()


def compute_features(
    candles: list[CandleBar],
    *,
    feature_version: str = "v1.0",
) -> pd.DataFrame:
    """Compute causal, leakage-safe technical indicators and market features."""
    if not candles:
        logger.warning("compute_features_empty_input")
        return pd.DataFrame()

    df = pd.DataFrame(
        [
            {
                "symbol": bar.symbol,
                "timeframe": bar.timeframe.value,
                "timestamp_utc": bar.timestamp_utc,
                "open": float(bar.open),
                "high": float(bar.high),
                "low": float(bar.low),
                "close": float(bar.close),
                "tick_volume": int(bar.tick_volume),
                "spread": int(bar.spread),
            }
            for bar in candles
        ]
    ).sort_values("timestamp_utc", kind="mergesort").reset_index(drop=True)

    close = df["close"]
    high = df["high"]
    low = df["low"]

    df["ema_20"] = close.ewm(span=20, adjust=False).mean()
    df["ema_50"] = close.ewm(span=50, adjust=False).mean()
    df["rsi_14"] = _compute_rsi(close, period=14)

    ema_12 = close.ewm(span=12, adjust=False).mean()
    ema_26 = close.ewm(span=26, adjust=False).mean()
    df["macd"] = ema_12 - ema_26
    df["macd_signal"] = df["macd"].ewm(span=9, adjust=False).mean()
    df["macd_hist"] = df["macd"] - df["macd_signal"]

    df["atr_14"] = _compute_atr(high, low, close, period=14)
    df["atr_pct"] = df["atr_14"] / close
    df["adx_14"] = _compute_adx(high, low, close, period=14)

    candle_range = (high - low).clip(lower=1e-9)
    df["body_range_ratio"] = (close - df["open"]).abs() / candle_range
    df["dist_ema_20_pct"] = (close - df["ema_20"]) / df["ema_20"]
    df["dist_ema_50_pct"] = (close - df["ema_50"]) / df["ema_50"]
    df["session"] = [classify_session(ts) for ts in df["timestamp_utc"]]
    df["feature_version"] = feature_version

    # Drop initial warmup rows where RSI/ATR/ADX are NaN
    result = df.dropna(subset=["rsi_14", "atr_14", "adx_14"]).reset_index(drop=True)
    logger.info(
        "features_computed",
        extra={
            "symbol": candles[0].symbol,
            "timeframe": candles[0].timeframe.value,
            "input_bars": len(df),
            "output_rows": len(result),
            "feature_version": feature_version,
        },
    )
    return result
