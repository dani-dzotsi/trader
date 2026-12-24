from decimal import Decimal
from typing import Any

from sqlalchemy import Engine, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.core.logging import get_logger
from app.strategies.base import DecisionOutcome, StrategySignal
from app.strategies.models import TradingDecisionRecord, TradingStrategyRecord

logger = get_logger(__name__)


class StrategyRepository:
    """PostgreSQL repository for strategy definitions and decision audit records."""

    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def register_strategy(
        self,
        name: str,
        version: str,
        config_json: dict[str, Any],
    ) -> TradingStrategyRecord:
        stmt = (
            pg_insert(TradingStrategyRecord)
            .values(name=name, version=version, config_json=config_json, is_active=True)
            .on_conflict_do_nothing(index_elements=["name", "version"])
        )
        with Session(self._engine) as session:
            session.execute(stmt)
            session.commit()
            record = session.scalar(
                select(TradingStrategyRecord).where(
                    TradingStrategyRecord.name == name,
                    TradingStrategyRecord.version == version,
                )
            )
            assert record is not None
            return record

    def record_decision(
        self,
        signal: StrategySignal,
        outcome: DecisionOutcome,
    ) -> TradingDecisionRecord:
        record = TradingDecisionRecord(
            decision_id=signal.decision_id,
            timestamp_utc=signal.timestamp_utc,
            symbol=signal.symbol,
            timeframe=signal.timeframe.value,
            strategy_name=signal.strategy_name,
            strategy_version=signal.strategy_version,
            direction=signal.direction.value,
            outcome=outcome.value,
            entry_price=Decimal(str(signal.entry_price)) if signal.entry_price else None,
            stop_loss=Decimal(str(signal.stop_loss)) if signal.stop_loss else None,
            take_profit=Decimal(str(signal.take_profit)) if signal.take_profit else None,
            h4_regime=signal.h4_regime.value,
            reason=signal.reason[:255],
            feature_snapshot=signal.feature_snapshot,
        )
        with Session(self._engine) as session:
            session.add(record)
            session.commit()
            session.refresh(record)

        logger.info(
            "trading_decision_recorded",
            extra={
                "decision_id": record.decision_id,
                "symbol": record.symbol,
                "direction": record.direction,
                "outcome": record.outcome,
            },
        )
        return record

    def update_decision_outcome(
        self,
        decision_id: str,
        outcome: DecisionOutcome,
        *,
        reason: str | None = None,
    ) -> TradingDecisionRecord:
        with Session(self._engine) as session:
            record = session.scalar(
                select(TradingDecisionRecord).where(
                    TradingDecisionRecord.decision_id == decision_id
                )
            )
            if record is None:
                raise KeyError(f"TradingDecisionRecord not found: {decision_id}")
            record.outcome = outcome.value
            if reason is not None:
                record.reason = reason[:255]
            session.commit()
            session.refresh(record)
        return record

    def list_decisions(self, symbol: str, limit: int = 100) -> list[TradingDecisionRecord]:
        stmt = (
            select(TradingDecisionRecord)
            .where(TradingDecisionRecord.symbol == symbol)
            .order_by(TradingDecisionRecord.timestamp_utc.desc())
            .limit(limit)
        )
        with Session(self._engine) as session:
            records = list(session.scalars(stmt))
        records.reverse()
        return records
