import pytest
from dotenv import dotenv_values
from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.database import create_db_engine
from app.execution.manager import ExecutionManager
from app.execution.models import OrderStatus, TradeOrder
from app.execution.repository import TradeOrderRepository
from app.mt5.exceptions import MT5ConnectionError
from app.mt5.mock_client import MT5MockClient
from app.mt5.schemas import OrderRequest, OrderSide


def test_postgres_trade_order_idempotency_and_reconciliation() -> None:
    env_values = dotenv_values(".env")
    database_url = env_values.get(
        "DATABASE_URL",
        "postgresql+psycopg://forex_user:change_me@localhost:5435/forex_ai",
    )
    settings = Settings(
        _env_file=None,
        database_url=database_url,
        mt5_login=12345678,
        mt5_password="secret",
        mt5_server="Exness-MT5Trial",
        trading_mode="demo",
        trading_enabled=True,
    )
    engine = create_db_engine(settings.database_url)
    keys = ["db-idem-1", "db-timeout-1"]

    with Session(engine) as session:
        session.execute(delete(TradeOrder).where(TradeOrder.idempotency_key.in_(keys)))
        session.commit()

    repo = TradeOrderRepository(engine)

    # 1. Idempotent demo order submission
    client_ok = MT5MockClient(settings, symbols=["EURUSD"])
    client_ok.connect()
    mgr_ok = ExecutionManager(settings, client_ok, repo)

    try:
        req1 = OrderRequest(
            idempotency_key="db-idem-1",
            symbol="EURUSD",
            side=OrderSide.BUY,
            volume=0.10,
            price=1.08500,
            stop_loss=1.08200,
            take_profit=1.09100,
        )
        first = mgr_ok.submit_demo_order(req1, explicit_authorization=True)
        second = mgr_ok.submit_demo_order(req1, explicit_authorization=True)

        assert first.status == OrderStatus.FILLED.value
        assert second.id == first.id
        assert len(client_ok.sent_requests) == 1
    finally:
        client_ok.disconnect()

    # 2. Timeout -> UNKNOWN -> Reconciled to FILLED
    client_timeout = MT5MockClient(settings, symbols=["EURUSD"], simulate_timeout_fill=True)
    client_timeout.connect()
    mgr_timeout = ExecutionManager(settings, client_timeout, repo)

    try:
        req2 = OrderRequest(
            idempotency_key="db-timeout-1",
            symbol="EURUSD",
            side=OrderSide.SELL,
            volume=0.10,
            price=1.08500,
            stop_loss=1.08800,
            take_profit=1.07900,
        )
        with pytest.raises(MT5ConnectionError):
            mgr_timeout.submit_demo_order(req2, explicit_authorization=True)

        unknown = repo.get_by_idempotency_key("db-timeout-1")
        assert unknown is not None
        assert unknown.status == OrderStatus.UNKNOWN.value

        reconciled = mgr_timeout.reconcile_pending_orders()
        assert len(reconciled) == 1
        assert reconciled[0].status == OrderStatus.FILLED.value
    finally:
        client_timeout.disconnect()
        with Session(engine) as session:
            session.execute(delete(TradeOrder).where(TradeOrder.idempotency_key.in_(keys)))
            session.commit()
        engine.dispose()
