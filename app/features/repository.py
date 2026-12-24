import pandas as pd
from sqlalchemy import Engine, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.logging import get_logger
from app.features.models import MarketFeature, MarketRegimeRecord
from app.features.regime import RegimeClassification
from app.mt5.schemas import Timeframe

logger = get_logger(__name__)


class FeatureRepository:
    """Idempotent PostgreSQL repository for market_features and market_regimes."""

    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def upsert_features(self, features_df: pd.DataFrame) -> int:
        if features_df.empty:
            return 0

        rows = [
            {
                "symbol": str(row["symbol"]),
                "timeframe": str(row["timeframe"]),
                "timestamp_utc": (
                    row["timestamp_utc"].to_pydatetime()
                    if hasattr(row["timestamp_utc"], "to_pydatetime")
                    else row["timestamp_utc"]
                ),
                "feature_version": str(row["feature_version"]),
                "ema_20": float(row["ema_20"]),
                "ema_50": float(row["ema_50"]),
                "rsi_14": float(row["rsi_14"]),
                "macd": float(row["macd"]),
                "macd_signal": float(row["macd_signal"]),
                "macd_hist": float(row["macd_hist"]),
                "atr_14": float(row["atr_14"]),
                "atr_pct": float(row["atr_pct"]),
                "adx_14": float(row["adx_14"]),
                "body_range_ratio": float(row["body_range_ratio"]),
                "dist_ema_20_pct": float(row["dist_ema_20_pct"]),
                "dist_ema_50_pct": float(row["dist_ema_50_pct"]),
                "session": str(row["session"]),
                "spread": int(row["spread"]),
            }
            for _, row in features_df.iterrows()
        ]

        stmt = (
            pg_insert(MarketFeature)
            .values(rows)
            .on_conflict_do_nothing(
                index_elements=["symbol", "timeframe", "timestamp_utc", "feature_version"]
            )
            .returning(MarketFeature.id)
        )

        try:
            with Session(self._engine) as session:
                inserted = len(list(session.scalars(stmt).all()))
                session.commit()
            logger.info(
                "features_persisted",
                extra={"submitted": len(rows), "inserted": inserted},
            )
            return inserted
        except SQLAlchemyError as exc:
            logger.error("features_persist_failed", extra={"error_type": type(exc).__name__})
            raise

    def upsert_regimes(self, regimes: list[RegimeClassification]) -> int:
        if not regimes:
            return 0

        rows = [
            {
                "symbol": r.symbol,
                "timeframe": r.timeframe.value,
                "timestamp_utc": r.timestamp_utc,
                "classifier_version": r.classifier_version,
                "regime": r.regime.value,
                "adx_14": r.adx_14,
                "atr_pct": r.atr_pct,
                "ema_spread_pct": r.ema_spread_pct,
            }
            for r in regimes
        ]

        stmt = (
            pg_insert(MarketRegimeRecord)
            .values(rows)
            .on_conflict_do_nothing(
                index_elements=["symbol", "timeframe", "timestamp_utc", "classifier_version"]
            )
            .returning(MarketRegimeRecord.id)
        )

        try:
            with Session(self._engine) as session:
                inserted = len(list(session.scalars(stmt).all()))
                session.commit()
            logger.info(
                "regimes_persisted",
                extra={"submitted": len(rows), "inserted": inserted},
            )
            return inserted
        except SQLAlchemyError as exc:
            logger.error("regimes_persist_failed", extra={"error_type": type(exc).__name__})
            raise

    def get_latest_features(
        self,
        symbol: str,
        timeframe: Timeframe,
        limit: int = 100,
    ) -> list[MarketFeature]:
        stmt = (
            select(MarketFeature)
            .where(
                MarketFeature.symbol == symbol,
                MarketFeature.timeframe == timeframe.value,
            )
            .order_by(MarketFeature.timestamp_utc.desc())
            .limit(limit)
        )
        with Session(self._engine) as session:
            records = list(session.scalars(stmt))
        records.reverse()
        return records

    def get_latest_regimes(
        self,
        symbol: str,
        timeframe: Timeframe,
        limit: int = 100,
    ) -> list[MarketRegimeRecord]:
        stmt = (
            select(MarketRegimeRecord)
            .where(
                MarketRegimeRecord.symbol == symbol,
                MarketRegimeRecord.timeframe == timeframe.value,
            )
            .order_by(MarketRegimeRecord.timestamp_utc.desc())
            .limit(limit)
        )
        with Session(self._engine) as session:
            records = list(session.scalars(stmt))
        records.reverse()
        return records
