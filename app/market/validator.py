from datetime import UTC, datetime

from app.core.logging import get_logger
from app.mt5.schemas import CandleBar, TickData

logger = get_logger(__name__)


class DataQualityError(Exception):
    """Raised when market ticks or candles fail data-quality validation."""


def validate_tick(
    tick: TickData,
    *,
    max_age_seconds: int = 60,
    now_utc: datetime | None = None,
) -> TickData:
    """Validate bid/ask ordering, positivity, and freshness of a market tick."""
    if tick.bid <= 0 or tick.ask <= 0:
        logger.error(
            "tick_validation_failed_non_positive_price",
            extra={"symbol": tick.symbol, "bid": tick.bid, "ask": tick.ask},
        )
        raise DataQualityError(f"Non-positive tick prices for {tick.symbol}")

    if tick.ask < tick.bid:
        logger.error(
            "tick_validation_failed_crossed_book",
            extra={"symbol": tick.symbol, "bid": tick.bid, "ask": tick.ask},
        )
        raise DataQualityError(f"Crossed bid/ask for {tick.symbol}: {tick.bid} > {tick.ask}")

    reference_time = now_utc or datetime.now(UTC)
    tick_time = (
        tick.timestamp_utc
        if tick.timestamp_utc.tzinfo is not None
        else tick.timestamp_utc.replace(tzinfo=UTC)
    )
    age_seconds = (reference_time - tick_time).total_seconds()
    if age_seconds > max_age_seconds:
        logger.error(
            "tick_validation_failed_stale",
            extra={"symbol": tick.symbol, "age_seconds": round(age_seconds, 2)},
        )
        raise DataQualityError(
            f"Stale tick for {tick.symbol}: age {age_seconds:.1f}s > {max_age_seconds}s"
        )

    logger.info(
        "tick_validated",
        extra={"symbol": tick.symbol, "bid": tick.bid, "ask": tick.ask},
    )
    return tick


def validate_candles(candles: list[CandleBar]) -> list[CandleBar]:
    """Validate candle completeness, OHLC invariants, and strict UTC timestamp order."""
    if not candles:
        logger.error("candle_validation_failed_empty")
        raise DataQualityError("Candle list is empty")

    prev_ts: datetime | None = None
    for idx, bar in enumerate(candles):
        if bar.open <= 0 or bar.high <= 0 or bar.low <= 0 or bar.close <= 0:
            logger.error(
                "candle_validation_failed_non_positive_price",
                extra={"symbol": bar.symbol, "index": idx},
            )
            raise DataQualityError(f"Non-positive OHLC price at index {idx}")

        if bar.high < max(bar.open, bar.close) or bar.low > min(bar.open, bar.close):
            logger.error(
                "candle_validation_failed_ohlc_invariant",
                extra={"symbol": bar.symbol, "timestamp": bar.timestamp_utc.isoformat()},
            )
            raise DataQualityError(
                f"Invalid OHLC relationship at {bar.timestamp_utc.isoformat()}"
            )

        if bar.tick_volume < 0 or bar.spread < 0:
            logger.error(
                "candle_validation_failed_negative_volume_or_spread",
                extra={"symbol": bar.symbol, "index": idx},
            )
            raise DataQualityError(f"Negative volume or spread at index {idx}")

        ts = (
            bar.timestamp_utc
            if bar.timestamp_utc.tzinfo is not None
            else bar.timestamp_utc.replace(tzinfo=UTC)
        )
        if prev_ts is not None:
            if ts == prev_ts:
                logger.error(
                    "candle_validation_failed_duplicate_timestamp",
                    extra={"symbol": bar.symbol, "timestamp": ts.isoformat()},
                )
                raise DataQualityError(f"Duplicate candle timestamp {ts.isoformat()}")
            if ts < prev_ts:
                logger.error(
                    "candle_validation_failed_out_of_order",
                    extra={"symbol": bar.symbol, "timestamp": ts.isoformat()},
                )
                raise DataQualityError(f"Out-of-order candle timestamp {ts.isoformat()}")
        prev_ts = ts

    logger.info(
        "candles_validated",
        extra={
            "symbol": candles[0].symbol,
            "timeframe": candles[0].timeframe.value,
            "count": len(candles),
        },
    )
    return candles
