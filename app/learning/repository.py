from typing import Any

from sqlalchemy import Engine, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.core.logging import get_logger
from app.learning.models import TradeAnalysisRecord, TradeOutcomeRecord

logger = get_logger(__name__)


class LearningRepository:
    """Idempotent PostgreSQL repository for trade_outcomes and trade_analysis."""

    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def upsert_outcome(self, values: dict[str, Any]) -> TradeOutcomeRecord:
        stmt = (
            pg_insert(TradeOutcomeRecord)
            .values(**values)
            .on_conflict_do_nothing(index_elements=["decision_id"])
        )
        with Session(self._engine) as session:
            session.execute(stmt)
            session.commit()
            record = session.scalar(
                select(TradeOutcomeRecord).where(
                    TradeOutcomeRecord.decision_id == values["decision_id"]
                )
            )
            assert record is not None
        logger.info(
            "trade_outcome_persisted",
            extra={
                "decision_id": record.decision_id,
                "is_win": record.is_win,
                "r_multiple": round(record.r_multiple, 3),
            },
        )
        return record

    def upsert_analysis(self, values: dict[str, Any]) -> TradeAnalysisRecord:
        stmt = (
            pg_insert(TradeAnalysisRecord)
            .values(**values)
            .on_conflict_do_nothing(index_elements=["decision_id"])
        )
        with Session(self._engine) as session:
            session.execute(stmt)
            session.commit()
            record = session.scalar(
                select(TradeAnalysisRecord).where(
                    TradeAnalysisRecord.decision_id == values["decision_id"]
                )
            )
            assert record is not None
        logger.info(
            "trade_analysis_persisted",
            extra={"decision_id": record.decision_id, "regime": record.regime},
        )
        return record

    def list_outcomes(
        self,
        *,
        symbol: str | None = None,
        limit: int = 500,
    ) -> list[TradeOutcomeRecord]:
        stmt = select(TradeOutcomeRecord)
        if symbol is not None:
            stmt = stmt.where(TradeOutcomeRecord.symbol == symbol)
        stmt = stmt.order_by(TradeOutcomeRecord.closed_at.asc()).limit(limit)
        with Session(self._engine) as session:
            return list(session.scalars(stmt))

    def list_analyses(self, *, limit: int = 500) -> list[TradeAnalysisRecord]:
        stmt = select(TradeAnalysisRecord).order_by(TradeAnalysisRecord.id.asc()).limit(limit)
        with Session(self._engine) as session:
            return list(session.scalars(stmt))
