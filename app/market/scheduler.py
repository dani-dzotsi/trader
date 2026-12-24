import asyncio

from app.core.logging import get_logger
from app.features.pipeline import FeaturePipelineService
from app.market.service import MarketDataService
from app.mt5.schemas import Timeframe

logger = get_logger(__name__)


class MarketIngestionRunner:
    """Periodic runner for H1/H4 candle ingestion and feature/regime updates."""

    def __init__(
        self,
        market_service: MarketDataService,
        feature_pipeline: FeaturePipelineService,
    ) -> None:
        self._market = market_service
        self._features = feature_pipeline

    def run_once(
        self,
        symbol: str,
        *,
        timeframes: tuple[Timeframe, ...] = (Timeframe.H4, Timeframe.H1),
        count: int = 200,
    ) -> dict[str, tuple[int, int, int]]:
        """Ingest candles and compute features/regimes for each timeframe."""
        summary: dict[str, tuple[int, int, int]] = {}
        for tf in timeframes:
            candles_inserted = self._market.ingest_candles(symbol, tf, count=count)
            features_inserted, regimes_inserted = self._features.run(
                symbol,
                tf,
                candle_limit=max(count, 500),
            )
            summary[tf.value] = (candles_inserted, features_inserted, regimes_inserted)
            logger.info(
                "ingestion_cycle_timeframe_completed",
                extra={
                    "symbol": symbol,
                    "timeframe": tf.value,
                    "candles_inserted": candles_inserted,
                    "features_inserted": features_inserted,
                    "regimes_inserted": regimes_inserted,
                },
            )
        return summary

    async def run_forever(
        self,
        symbol: str,
        *,
        interval_seconds: float,
        stop_event: asyncio.Event,
        timeframes: tuple[Timeframe, ...] = (Timeframe.H4, Timeframe.H1),
        count: int = 200,
    ) -> None:
        """Run periodic ingestion until stop_event is set."""
        logger.info(
            "ingestion_runner_started",
            extra={"symbol": symbol, "interval_seconds": interval_seconds},
        )
        while not stop_event.is_set():
            try:
                self.run_once(symbol, timeframes=timeframes, count=count)
            except Exception as exc:
                logger.exception(
                    "ingestion_runner_cycle_failed",
                    extra={"symbol": symbol, "error_type": type(exc).__name__},
                )
            try:
                await asyncio.wait_for(stop_event.wait(), timeout=interval_seconds)
            except TimeoutError:
                continue
        logger.info("ingestion_runner_stopped", extra={"symbol": symbol})
