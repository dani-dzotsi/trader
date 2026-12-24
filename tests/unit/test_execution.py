from datetime import UTC, datetime
from types import SimpleNamespace

import pytest

from app.core.config import Settings
from app.execution.exceptions import ExecutionAuthorizationError, ExecutionValidationError
from app.execution.manager import ExecutionManager
from app.execution.models import OrderStatus, TradeOrder
from app.execution.repository import TradeOrderRepository
from app.execution.sizing import calculate_position_size
from app.mt5.exceptions import MT5ConnectionError
from app.mt5.live_client import MT5LiveClient
from app.mt5.mock_client import MT5MockClient
from app.mt5.schemas import AccountInfo, OrderRequest, OrderSide, SymbolInfo, TradeMode


def _make_settings(**overrides: object) -> Settings:
    defaults: dict[str, object] = {
        "database_url": "postgresql+psycopg://u:p@localhost:5435/db",
        "mt5_login": 12345678,
        "mt5_password": "secret",
        "mt5_server": "Exness-MT5Trial",
        "trading_mode": "demo",
        "trading_enabled": True,
    }
    defaults.update(overrides)
    return Settings(_env_file=None, **defaults)  # type: ignore[arg-type]


class _InMemoryOrderRepo(TradeOrderRepository):
    def __init__(self) -> None:
        self._orders: dict[str, TradeOrder] = {}
        self._seq = 0

    def get_by_idempotency_key(self, idempotency_key: str) -> TradeOrder | None:
        return self._orders.get(idempotency_key)

    def create_order(
        self,
        request: OrderRequest,
        *,
        status: OrderStatus = OrderStatus.PENDING,
        error_reason: str | None = None,
    ) -> TradeOrder:
        self._seq += 1
        now = datetime.now(UTC)
        order = TradeOrder(
            id=self._seq,
            idempotency_key=request.idempotency_key,
            symbol=request.symbol,
            side=request.side.value,
            volume=request.volume,
            entry_price=request.price,
            stop_loss=request.stop_loss,
            take_profit=request.take_profit,
            status=status.value,
            error_reason=error_reason,
            created_at=now,
            updated_at=now,
        )
        self._orders[request.idempotency_key] = order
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
        order = self._orders[idempotency_key]
        order.status = OrderStatus.FILLED.value
        order.retcode = retcode
        order.broker_order_id = broker_order_id
        order.broker_deal_id = broker_deal_id
        order.broker_position_id = broker_position_id
        order.error_reason = None
        return order

    def mark_rejected(
        self,
        idempotency_key: str,
        *,
        retcode: int | None,
        error_reason: str,
    ) -> TradeOrder:
        order = self._orders[idempotency_key]
        order.status = OrderStatus.REJECTED.value
        order.retcode = retcode
        order.error_reason = error_reason
        return order

    def mark_unknown(self, idempotency_key: str, *, error_reason: str) -> TradeOrder:
        order = self._orders[idempotency_key]
        order.status = OrderStatus.UNKNOWN.value
        order.error_reason = error_reason
        return order

    def mark_reconciled_unfilled(self, idempotency_key: str, *, reason: str) -> TradeOrder:
        order = self._orders[idempotency_key]
        order.status = OrderStatus.RECONCILED.value
        order.error_reason = reason
        return order

    def list_unresolved(self) -> list[TradeOrder]:
        return [
            o
            for o in self._orders.values()
            if o.status in {OrderStatus.UNKNOWN.value, OrderStatus.SUBMITTED.value}
        ]


def _sample_request(key: str = "order-1") -> OrderRequest:
    return OrderRequest(
        idempotency_key=key,
        symbol="EURUSD",
        side=OrderSide.BUY,
        volume=0.16,
        price=1.08500,
        stop_loss=1.08200,
        take_profit=1.09100,
    )


def test_position_sizing_rounds_down_and_rejects_below_min() -> None:
    account = AccountInfo(
        login=12345678,
        server="Exness-MT5Trial",
        trade_mode=TradeMode.DEMO,
        balance=10000.0,
        equity=10000.0,
        margin=0.0,
        margin_free=10000.0,
        currency="USD",
        leverage=200,
        trade_allowed=True,
        trade_expert=True,
    )
    sym = SymbolInfo(
        name="EURUSD",
        digits=5,
        point=0.00001,
        contract_size=100000.0,
        volume_min=0.01,
        volume_max=100.0,
        volume_step=0.01,
        spread=12,
        trade_allowed=True,
    )

    # $10,000 * 0.005 = $50 risk; 30 pips (0.0030) * 100,000 = $300/lot -> 0.1666 -> 0.16
    lots = calculate_position_size(
        account,
        sym,
        entry_price=1.08500,
        stop_loss=1.08200,
        risk_fraction=0.005,
    )
    assert lots == 0.16

    # Tiny equity where calculated volume < 0.01 must fail loudly
    small_account = account.model_copy(update={"equity": 100.0})
    with pytest.raises(ExecutionValidationError):
        calculate_position_size(
            small_account,
            sym,
            entry_price=1.08500,
            stop_loss=1.08200,
            risk_fraction=0.005,
        )


def test_authorization_gates_block_unauthorized_or_disabled_execution() -> None:
    client = MT5MockClient(_make_settings())
    client.connect()
    repo = _InMemoryOrderRepo()

    # Missing explicit_authorization
    mgr = ExecutionManager(_make_settings(trading_enabled=True), client, repo)
    with pytest.raises(ExecutionAuthorizationError):
        mgr.submit_demo_order(_sample_request(), explicit_authorization=False)

    # TRADING_ENABLED=False
    mgr_disabled = ExecutionManager(_make_settings(trading_enabled=False), client, repo)
    with pytest.raises(ExecutionAuthorizationError):
        mgr_disabled.submit_demo_order(_sample_request(), explicit_authorization=True)

    # Non-demo mode
    mgr_live = ExecutionManager(_make_settings(trading_mode="real"), client, repo)
    with pytest.raises(ExecutionAuthorizationError):
        mgr_live.submit_demo_order(_sample_request(), explicit_authorization=True)

    assert len(client.sent_requests) == 0


def test_invalid_geometry_and_order_check_rejection() -> None:
    settings = _make_settings()
    client = MT5MockClient(settings, reject_check=True)
    client.connect()
    repo = _InMemoryOrderRepo()
    mgr = ExecutionManager(settings, client, repo)

    bad_sl = _sample_request("bad-sl").model_copy(update={"stop_loss": 1.09000})
    with pytest.raises(ExecutionValidationError):
        mgr.submit_demo_order(bad_sl, explicit_authorization=True)

    rejected = mgr.submit_demo_order(_sample_request("check-fail"), explicit_authorization=True)
    assert rejected.status == OrderStatus.REJECTED.value
    assert len(client.sent_requests) == 0


def test_happy_path_and_idempotent_retry() -> None:
    settings = _make_settings()
    client = MT5MockClient(settings)
    client.connect()
    repo = _InMemoryOrderRepo()
    mgr = ExecutionManager(settings, client, repo)

    first = mgr.submit_demo_order(_sample_request("idem-1"), explicit_authorization=True)
    second = mgr.submit_demo_order(_sample_request("idem-1"), explicit_authorization=True)

    assert first.status == OrderStatus.FILLED.value
    assert first.broker_order_id is not None
    assert first.broker_deal_id is not None
    assert second.id == first.id
    assert len(client.sent_requests) == 1


def test_timeout_marks_unknown_and_reconciles_broker_fill() -> None:
    settings = _make_settings()
    client = MT5MockClient(settings, simulate_timeout_fill=True)
    client.connect()
    repo = _InMemoryOrderRepo()
    mgr = ExecutionManager(settings, client, repo)

    with pytest.raises(MT5ConnectionError):
        mgr.submit_demo_order(_sample_request("timeout-1"), explicit_authorization=True)

    recorded = repo.get_by_idempotency_key("timeout-1")
    assert recorded is not None
    assert recorded.status == OrderStatus.UNKNOWN.value

    reconciled = mgr.reconcile_pending_orders()
    assert len(reconciled) == 1
    assert reconciled[0].status == OrderStatus.FILLED.value
    assert reconciled[0].broker_deal_id is not None


def test_live_client_order_check_send_and_deals_with_fake_mt5() -> None:
    settings = _make_settings()
    fake_mt5 = SimpleNamespace(
        ACCOUNT_TRADE_MODE_DEMO=0,
        TRADE_ACTION_DEAL=1,
        ORDER_TYPE_BUY=0,
        ORDER_TYPE_SELL=1,
        ORDER_TIME_GTC=0,
        ORDER_FILLING_IOC=1,
        TRADE_RETCODE_DONE=10009,
        initialize=lambda **_kw: True,
        shutdown=lambda: None,
        last_error=lambda: (0, "OK"),
        terminal_info=lambda: SimpleNamespace(connected=True, trade_allowed=True),
        account_info=lambda: SimpleNamespace(
            login=12345678,
            server="Exness-MT5Trial",
            trade_mode=0,
            balance=10000.0,
            equity=10000.0,
            margin=0.0,
            margin_free=10000.0,
            currency="USD",
            leverage=200,
            trade_allowed=True,
            trade_expert=True,
        ),
        order_check=lambda _req: SimpleNamespace(
            retcode=0,
            margin=120.0,
            margin_free=9880.0,
            comment="Done",
        ),
        order_send=lambda _req: SimpleNamespace(
            retcode=10009,
            order=5001,
            deal=6001,
            volume=0.16,
            price=1.08500,
            comment="Executed",
        ),
        history_deals_get=lambda *_args, **_kw: [
            SimpleNamespace(
                ticket=6001,
                order=5001,
                position_id=5001,
                symbol="EURUSD",
                volume=0.16,
                price=1.08500,
                profit=0.0,
                comment="live-1",
            )
        ],
    )

    client = MT5LiveClient(settings, _mt5_module=fake_mt5)
    client.connect()
    try:
        req = _sample_request("live-1")
        chk = client.check_order(req)
        assert chk.valid is True
        res = client.send_order(req)
        assert res.success is True
        assert res.order_id == 5001
        deals = client.get_deals(5001)
        assert len(deals) == 1
        assert deals[0].deal_id == 6001
    finally:
        client.disconnect()
