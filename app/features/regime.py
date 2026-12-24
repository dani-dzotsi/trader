from datetime import datetime
from enum import StrEnum

import pandas as pd
from pydantic import BaseModel, ConfigDict

from app.core.logging import get_logger
from app.mt5.schemas import Timeframe

logger = get_logger(__name__)


class MarketRegime(StrEnum):
    """Discrete market regime classifications."""

    TRENDING_UP = "TRENDING_UP"
    TRENDING_DOWN = "TRENDING_DOWN"
    RANGING = "RANGING"
    HIGH_VOLATILITY = "HIGH_VOLATILITY"


class RegimeClassification(BaseModel):
    """Classified market regime snapshot for a single candle timestamp."""

    model_config = ConfigDict(frozen=True)

    symbol: str
    timeframe: Timeframe
    timestamp_utc: datetime
    regime: MarketRegime
    adx_14: float
    atr_pct: float
    ema_spread_pct: float
    classifier_version: str


class MarketRegimeClassifier:
    """Deterministic rule-based market regime classifier."""

    def __init__(
        self,
        *,
        adx_trend_threshold: float = 25.0,
        high_volatility_atr_pct: float = 0.0035,
        classifier_version: str = "v1.0",
    ) -> None:
        self._adx_trend_threshold = adx_trend_threshold
        self._high_volatility_atr_pct = high_volatility_atr_pct
        self._version = classifier_version

    def classify_row(self, row: pd.Series) -> RegimeClassification:
        adx_14 = float(row["adx_14"])
        atr_pct = float(row["atr_pct"])
        ema_20 = float(row["ema_20"])
        ema_50 = float(row["ema_50"])
        ema_spread_pct = (ema_20 - ema_50) / ema_50 if ema_50 else 0.0

        if atr_pct >= self._high_volatility_atr_pct:
            regime = MarketRegime.HIGH_VOLATILITY
        elif adx_14 >= self._adx_trend_threshold and ema_20 > ema_50:
            regime = MarketRegime.TRENDING_UP
        elif adx_14 >= self._adx_trend_threshold and ema_20 < ema_50:
            regime = MarketRegime.TRENDING_DOWN
        else:
            regime = MarketRegime.RANGING

        return RegimeClassification(
            symbol=str(row["symbol"]),
            timeframe=Timeframe(str(row["timeframe"])),
            timestamp_utc=row["timestamp_utc"].to_pydatetime()
            if hasattr(row["timestamp_utc"], "to_pydatetime")
            else row["timestamp_utc"],
            regime=regime,
            adx_14=adx_14,
            atr_pct=atr_pct,
            ema_spread_pct=ema_spread_pct,
            classifier_version=self._version,
        )

    def classify_dataframe(self, features_df: pd.DataFrame) -> list[RegimeClassification]:
        if features_df.empty:
            logger.warning("regime_classification_empty_dataframe")
            return []

        results = [self.classify_row(row) for _, row in features_df.iterrows()]
        logger.info(
            "regimes_classified",
            extra={
                "symbol": results[0].symbol,
                "timeframe": results[0].timeframe.value,
                "count": len(results),
                "latest_regime": results[-1].regime.value,
                "classifier_version": self._version,
            },
        )
        return results
