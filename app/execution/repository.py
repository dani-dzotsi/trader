from decimal import Decimal

from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from app.core.logging import get_logger
from app.execution.models import OrderStatus, TradeOrder
from app.mt5.schemas import OrderRequest

logger = get_logger(__name__)


class TradeOrderRepository:
    """PostgreSQL repository for idempotent order intent and broker state tracking."""

    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def get_by_idempotency_key(self, idempotency_key: str) -> TradeOrder | None:
        stmt = select(TradeOrder).where(TradeOrder.idempotency_key == idempotency_key)
        with Session(self._engine) as session:
            return session.scalar(stmt)

    def create_order(
        self,
        request: OrderRequest,
        *,
        status: OrderStatus = OrderStatus.PENDING,
        error_reason: str | None = None,
    ) -> TradeOrder:
        order = TradeOrder(
            idempotency_key=request.idempotency_key,
            symbol=request.symbol,
            side=request.side.value,
            volume=Decimal(str(request.volume)),
            entry_price=Decimal(str(request.price)),
            stop_loss=Decimal(str(request.stop_loss)),
            take_profit=Decimal(str(request.take_profit)),
            status=status.value,
            error_reason=error_reason,
        )
        with Session(self._engine) as session:
            session.add(order)
            session.commit()
            session.refresh(order)
        logger.info(
            "trade_order_created",
            extra={"idempotency_key": order.idempotency_key, "status": order.status},
        )
        return order

    def mark_filled(
        self,
        idempotency_key: str,
        *,
        retcode: int | None,
        broker_order_id: int | None,
        broker_deal_id: int | None,
        broker_position_id: int | None,
    ) -> TradeOrder:
        with Session(self._engine) as session:
            order = session.scalar(
                select(TradeOrder).where(TradeOrder.idempotency_key == idempotency_key)
            )
            if order is None:
                raise KeyError(f"TradeOrder not found: {idempotency_key}")
            order.status = OrderStatus.FILLED.value
            order.retcode = retcode
            order.broker_order_id = broker_order_id
            order.broker_deal_id = broker_deal_id
            order.broker_position_id = broker_position_id
            order.error_reason = None
            session.commit()
            session.refresh(order)
        return order

    def mark_rejected(
        self,
        idempotency_key: str,
        *,
        retcode: int | None,
        error_reason: str,
    ) -> TradeOrder:
        with Session(self._engine) as session:
            order = session.scalar(
                select(TradeOrder).where(TradeOrder.idempotency_key == idempotency_key)
            )
            if order is None:
                raise KeyError(f"TradeOrder not found: {idempotency_key}")
            order.status = OrderStatus.REJECTED.value
            order.retcode = retcode
            order.error_reason = error_reason[:255]
            session.commit()
            session.refresh(order)
        return order

    def mark_unknown(self, idempotency_key: str, *, error_reason: str) -> TradeOrder:
        with Session(self._engine) as session:
            order = session.scalar(
                select(TradeOrder).where(TradeOrder.idempotency_key == idempotency_key)
            )
            if order is None:
                raise KeyError(f"TradeOrder not found: {idempotency_key}")
            order.status = OrderStatus.UNKNOWN.value
            order.error_reason = error_reason[:255]
            session.commit()
            session.refresh(order)
        return order

    def mark_reconciled_unfilled(self, idempotency_key: str, *, reason: str) -> TradeOrder:
        with Session(self._engine) as session:
            order = session.scalar(
                select(TradeOrder).where(TradeOrder.idempotency_key == idempotency_key)
            )
            if order is None:
                raise KeyError(f"TradeOrder not found: {idempotency_key}")
            order.status = OrderStatus.RECONCILED.value
            order.error_reason = reason[:255]
            session.commit()
            session.refresh(order)
        return order

    def list_unresolved(self) -> list[TradeOrder]:
        stmt = select(TradeOrder).where(
            TradeOrder.status.in_([OrderStatus.UNKNOWN.value, OrderStatus.SUBMITTED.value])
        )
        with Session(self._engine) as session:
            return list(session.scalars(stmt))
