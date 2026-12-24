from datetime import UTC, datetime, timedelta

from app.core.config import Settings
from app.core.logging import get_logger
from app.mt5.client import validate_credentials, validate_demo_account
from app.mt5.exceptions import MT5ConnectionError, MT5MarketDataError, MT5SymbolError
from app.mt5.schemas import (
    AccountInfo,
    CandleBar,
    DealInfo,
    OrderCheckResult,
    OrderExecutionResult,
    OrderRequest,
    PositionInfo,
    SymbolInfo,
    TerminalInfo,
    TickData,
    Timeframe,
    TradeMode,
)

logger = get_logger(__name__)


def _default_candles(symbol: str, timeframe: Timeframe, count: int) -> list[CandleBar]:
    step = timedelta(hours=1 if timeframe == Timeframe.H1 else 4)
    base_time = datetime(2026, 12, 1, 0, 0, tzinfo=UTC)
    bars: list[CandleBar] = []
    for idx in range(count):
        price = round(1.0800 + idx * 0.0005, 5)
        bars.append(
            CandleBar(
                symbol=symbol,
                timeframe=timeframe,
                timestamp_utc=base_time + step * idx,
                open=price,
                high=round(price + 0.0012, 5),
                low=round(price - 0.0008, 5),
                close=round(price + 0.0004, 5),
                tick_volume=100 + idx,
                spread=12,
            )
        )
    return bars


class MT5MockClient:
    """In-memory MT5Client implementation for Ubuntu development and unit testing."""

    def __init__(
        self,
        settings: Settings,
        *,
        terminal_info: TerminalInfo | None = None,
        account_info: AccountInfo | None = None,
        positions: list[PositionInfo] | None = None,
        symbols: list[str] | None = None,
        symbol_infos: dict[str, SymbolInfo] | None = None,
        ticks: dict[str, TickData] | None = None,
        candles: dict[tuple[str, Timeframe], list[CandleBar]] | None = None,
        fail_attempts: int = 0,
        reject_check: bool = False,
        reject_send: bool = False,
        simulate_timeout_fill: bool = False,
    ) -> None:
        self._settings = settings
        self._connected = False
        self._remaining_failures = fail_attempts

        self._terminal_info = terminal_info or TerminalInfo(
            connected=True,
            trade_allowed=True,
            name="MetaTrader 5 Mock",
            build=4000,
            path="mock://mt5",
        )
        self._account_info = account_info or AccountInfo(
            login=settings.mt5_login or 12345678,
            server=settings.mt5_server or "Exness-MT5Trial",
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
        self._positions = positions or []
        self._symbols = symbols if symbols is not None else [settings.trading_symbol]
        self._selected_symbols: set[str] = set()
        self._symbol_infos = symbol_infos or {
            sym: SymbolInfo(
                name=sym,
                digits=5,
                point=0.00001,
                contract_size=100000.0,
                volume_min=0.01,
                volume_max=100.0,
                volume_step=0.01,
                spread=12,
                trade_allowed=True,
            )
            for sym in self._symbols
        }
        self._ticks = ticks or {}
        self._candles = candles or {}
        self._reject_check = reject_check
        self._reject_send = reject_send
        self._simulate_timeout_fill = simulate_timeout_fill
        self.sent_requests: list[OrderRequest] = []
        self._deals: list[DealInfo] = []
        self._next_id = 1000

    def _require_connected(self) -> None:
        if not self._connected:
            raise MT5ConnectionError("MT5 mock client is not connected")

    def connect(self) -> bool:
        validate_credentials(self._settings)

        if self._remaining_failures > 0:
            self._remaining_failures -= 1
            logger.error("mt5_mock_initialize_failed", extra={"reason": "simulated_failure"})
            raise MT5ConnectionError("Simulated MT5 terminal initialization failure")

        self._connected = True
        try:
            validate_demo_account(self._settings, self._terminal_info, self._account_info)
        except Exception:
            self.disconnect()
            raise

        logger.info("mt5_mock_connected", extra={"login": self._account_info.login})
        return True

    def disconnect(self) -> None:
        if self._connected:
            self._connected = False
            logger.info("mt5_mock_disconnected")

    def reconnect(self, max_attempts: int = 3) -> bool:
        self.disconnect()
        last_error: Exception | None = None
        for attempt in range(1, max_attempts + 1):
            try:
                logger.info(
                    "mt5_mock_reconnect_attempt",
                    extra={"attempt": attempt, "max_attempts": max_attempts},
                )
                return self.connect()
            except MT5ConnectionError as exc:
                last_error = exc
                logger.warning(
                    "mt5_mock_reconnect_failed",
                    extra={"attempt": attempt, "error": str(exc)},
                )

        raise MT5ConnectionError(
            f"Failed to reconnect after {max_attempts} attempts"
        ) from last_error

    def is_connected(self) -> bool:
        return self._connected

    def get_terminal_info(self) -> TerminalInfo:
        self._require_connected()
        return self._terminal_info

    def get_account_info(self) -> AccountInfo:
        self._require_connected()
        return self._account_info

    def get_positions(self, symbol: str | None = None) -> list[PositionInfo]:
        self._require_connected()
        if symbol is None:
            return list(self._positions)
        return [pos for pos in self._positions if pos.symbol == symbol]

    def list_symbols(self) -> list[str]:
        self._require_connected()
        return list(self._symbols)

    def select_symbol(self, symbol: str) -> bool:
        self._require_connected()
        if symbol not in self._symbols:
            raise MT5SymbolError(f"Symbol '{symbol}' is not available")
        self._selected_symbols.add(symbol)
        return True

    def get_symbol_info(self, symbol: str) -> SymbolInfo:
        self._require_connected()
        info = self._symbol_infos.get(symbol)
        if info is None:
            raise MT5SymbolError(f"Symbol info unavailable for '{symbol}'")
        return info

    def get_market_tick(self, symbol: str) -> TickData:
        self._require_connected()
        if symbol not in self._symbols:
            raise MT5SymbolError(f"Symbol '{symbol}' is not available")
        if symbol in self._ticks:
            return self._ticks[symbol]
        return TickData(
            symbol=symbol,
            bid=1.08500,
            ask=1.08512,
            spread_points=12,
            timestamp_utc=datetime.now(UTC),
        )

    def get_historical_rates(
        self,
        symbol: str,
        timeframe: Timeframe,
        count: int,
    ) -> list[CandleBar]:
        self._require_connected()
        if symbol not in self._symbols:
            raise MT5SymbolError(f"Symbol '{symbol}' is not available")
        if count <= 0:
            raise MT5MarketDataError("Candle count must be positive")
        if (symbol, timeframe) in self._candles:
            return list(self._candles[(symbol, timeframe)][-count:])
        return _default_candles(symbol, timeframe, count)

    def check_order(self, request: OrderRequest) -> OrderCheckResult:
        self._require_connected()
        if self._reject_check:
            return OrderCheckResult(
                valid=False,
                retcode=10019,
                margin=0.0,
                margin_free=self._account_info.margin_free,
                comment="Not enough money",
            )
        return OrderCheckResult(
            valid=True,
            retcode=0,
            margin=100.0,
            margin_free=max(self._account_info.margin_free - 100.0, 0.0),
            comment="Done",
        )

    def send_order(self, request: OrderRequest) -> OrderExecutionResult:
        self._require_connected()
        self.sent_requests.append(request)

        if self._reject_send:
            return OrderExecutionResult(
                success=False,
                retcode=10014,
                comment="Invalid volume",
            )

        self._next_id += 1
        order_id = self._next_id
        deal_id = self._next_id + 10000
        position_id = self._next_id + 20000

        self._positions.append(
            PositionInfo(
                ticket=position_id,
                symbol=request.symbol,
                volume=request.volume,
                type=request.side.value,
                price_open=request.price,
                sl=request.stop_loss,
                tp=request.take_profit,
                profit=0.0,
            )
        )
        self._deals.append(
            DealInfo(
                deal_id=deal_id,
                order_id=order_id,
                position_id=position_id,
                symbol=request.symbol,
                volume=request.volume,
                price=request.price,
                profit=0.0,
                comment=request.idempotency_key,
            )
        )

        if self._simulate_timeout_fill:
            raise MT5ConnectionError("Simulated timeout after broker accepted order")

        return OrderExecutionResult(
            success=True,
            retcode=10009,
            order_id=order_id,
            deal_id=deal_id,
            position_id=position_id,
            filled_volume=request.volume,
            filled_price=request.price,
            comment="Request executed",
        )

    def get_deals(self, order_id: int | None = None) -> list[DealInfo]:
        self._require_connected()
        if order_id is None:
            return list(self._deals)
        return [deal for deal in self._deals if deal.order_id == order_id]
