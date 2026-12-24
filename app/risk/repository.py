from typing import Any

from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from app.core.logging import get_logger
from app.risk.models import RiskEventRecord
from app.risk.schemas import RiskEventType

logger = get_logger(__name__)


class RiskRepository:
    """PostgreSQL repository for risk_events audit records."""

    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def record_event(
        self,
        *,
        symbol: str,
        event_type: RiskEventType,
        reason: str,
        decision_id: str | None = None,
        account_equity: float | None = None,
        daily_loss_pct: float | None = None,
        drawdown_pct: float | None = None,
        spread_points: int | None = None,
        details: dict[str, Any] | None = None,
    ) -> RiskEventRecord:
        record = RiskEventRecord(
            decision_id=decision_id,
            symbol=symbol,
            event_type=event_type.value,
            reason=reason[:255],
            account_equity=account_equity,
            daily_loss_pct=daily_loss_pct,
            drawdown_pct=drawdown_pct,
            spread_points=spread_points,
            details_json=details or {},
        )
        with Session(self._engine) as session:
            session.add(record)
            session.commit()
            session.refresh(record)
        logger.info(
            "risk_event_recorded",
            extra={
                "symbol": symbol,
                "event_type": event_type.value,
                "decision_id": decision_id,
            },
        )
        return record

    def list_events(
        self,
        *,
        symbol: str | None = None,
        limit: int = 100,
    ) -> list[RiskEventRecord]:
        stmt = select(RiskEventRecord)
        if symbol is not None:
            stmt = stmt.where(RiskEventRecord.symbol == symbol)
        stmt = stmt.order_by(RiskEventRecord.id.desc()).limit(limit)
        with Session(self._engine) as session:
            records = list(session.scalars(stmt))
        records.reverse()
        return records
