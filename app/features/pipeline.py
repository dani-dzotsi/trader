from datetime import UTC, datetime, timedelta

from app.core.logging import get_logger
from app.features.indicators import compute_features
from app.features.regime import MarketRegimeClassifier
from app.features.repository import FeatureRepository
from app.market.repository import CandleRepository
from app.mt5.schemas import CandleBar, Timeframe

logger = get_logger(__name__)


def _is_forex_weekend_gap(start_utc: datetime, end_utc: datetime) -> bool:
    """Return True if a gap spans the standard Friday-to-Sunday Forex market close."""
    s = start_utc.astimezone(UTC) if start_utc.tzinfo else start_utc.replace(tzinfo=UTC)
    e = end_utc.astimezone(UTC) if end_utc.tzinfo else end_utc.replace(tzinfo=UTC)
    # Friday weekday() == 4, Sunday weekday() == 6
    return s.weekday() == 4 and e.weekday() in {6, 0} and (e - s) <= timedelta(hours=52)


def detect_candle_gaps(
    candles: list[CandleBar],
    timeframe: Timeframe,
) -> list[tuple[datetime, datetime]]:
    """Detect unexpected weekday gaps in chronological candle series."""
    if len(candles) < 2:
        return []

    expected_step = timedelta(hours=1 if timeframe == Timeframe.H1 else 4)
    gaps: list[tuple[datetime, datetime]] = []

    for prev_bar, curr_bar in zip(candles, candles[1:]):
        delta = curr_bar.timestamp_utc - prev_bar.timestamp_utc
        if delta > expected_step and not _is_forex_weekend_gap(
            prev_bar.timestamp_utc, curr_bar.timestamp_utc
        ):
            gaps.append((prev_bar.timestamp_utc, curr_bar.timestamp_utc))

    if gaps:
        logger.warning(
            "candle_gaps_detected",
            extra={
                "symbol": candles[0].symbol,
                "timeframe": timeframe.value,
                "gap_count": len(gaps),
            },
        )
    return gaps


class FeaturePipelineService:
    """Orchestrates gap detection, feature calculation, regime classification, and persistence."""

    def __init__(
        self,
        candle_repo: CandleRepository,
        feature_repo: FeatureRepository,
        classifier: MarketRegimeClassifier | None = None,
        *,
        feature_version: str = "v1.0",
    ) -> None:
        self._candle_repo = candle_repo
        self._feature_repo = feature_repo
        self._classifier = classifier or MarketRegimeClassifier()
        self._feature_version = feature_version

    def run(
        self,
        symbol: str,
        timeframe: Timeframe,
        *,
        candle_limit: int = 500,
    ) -> tuple[int, int]:
        """Compute and idempotently persist features and regimes for stored candles."""
        candles = self._candle_repo.get_candles(symbol, timeframe, limit=candle_limit)
        if not candles:
            logger.warning(
                "feature_pipeline_no_candles",
                extra={"symbol": symbol, "timeframe": timeframe.value},
            )
            return (0, 0)

        detect_candle_gaps(candles, timeframe)
        features_df = compute_features(candles, feature_version=self._feature_version)
        if features_df.empty:
            logger.info(
                "feature_pipeline_insufficient_warmup",
                extra={
                    "symbol": symbol,
                    "timeframe": timeframe.value,
                    "candles": len(candles),
                },
            )
            return (0, 0)

        regimes = self._classifier.classify_dataframe(features_df)
        inserted_features = self._feature_repo.upsert_features(features_df)
        inserted_regimes = self._feature_repo.upsert_regimes(regimes)
        return (inserted_features, inserted_regimes)
