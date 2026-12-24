from decimal import Decimal

from sqlalchemy import Engine, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.logging import get_logger
from app.market.models import MarketCandle
from app.mt5.schemas import CandleBar, Timeframe

logger = get_logger(__name__)


class CandleRepository:
    """Idempotent PostgreSQL repository for OHLC market candles."""

    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def upsert_candles(self, candles: list[CandleBar]) -> int:
        """Insert candles idempotently, ignoring duplicates on (symbol, timeframe, timestamp)."""
        if not candles:
            return 0

        rows = [
            {
                "symbol": bar.symbol,
                "timeframe": bar.timeframe.value,
                "timestamp_utc": bar.timestamp_utc,
                "open": Decimal(str(bar.open)),
                "high": Decimal(str(bar.high)),
                "low": Decimal(str(bar.low)),
                "close": Decimal(str(bar.close)),
                "tick_volume": bar.tick_volume,
                "spread": bar.spread,
            }
            for bar in candles
        ]

        stmt = (
            pg_insert(MarketCandle)
            .values(rows)
            .on_conflict_do_nothing(index_elements=["symbol", "timeframe", "timestamp_utc"])
            .returning(MarketCandle.id)
        )

        try:
            with Session(self._engine) as session:
                inserted_ids = list(session.scalars(stmt).all())
                session.commit()
                inserted = len(inserted_ids)
            logger.info(
                "candles_persisted",
                extra={
                    "symbol": candles[0].symbol,
                    "timeframe": candles[0].timeframe.value,
                    "submitted": len(candles),
                    "inserted": inserted,
                },
            )
            return inserted
        except SQLAlchemyError as exc:
            logger.error(
                "candles_persist_failed",
                extra={"error_type": type(exc).__name__},
            )
            raise

    def get_candles(
        self,
        symbol: str,
        timeframe: Timeframe,
        limit: int = 100,
    ) -> list[CandleBar]:
        """Query persisted candles ordered chronologically (oldest first within limit)."""
        stmt = (
            select(MarketCandle)
            .where(
                MarketCandle.symbol == symbol,
                MarketCandle.timeframe == timeframe.value,
            )
            .order_by(MarketCandle.timestamp_utc.desc())
            .limit(limit)
        )

        with Session(self._engine) as session:
            records = list(session.scalars(stmt))

        records.reverse()
        return [
            CandleBar(
                symbol=rec.symbol,
                timeframe=Timeframe(rec.timeframe),
                timestamp_utc=rec.timestamp_utc,
                open=float(rec.open),
                high=float(rec.high),
                low=float(rec.low),
                close=float(rec.close),
                tick_volume=rec.tick_volume,
                spread=rec.spread,
            )
            for rec in records
        ]
