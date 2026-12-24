from datetime import UTC, datetime
from typing import Any

from app.core.config import Settings
from app.core.logging import get_logger
from app.mt5.client import validate_credentials, validate_demo_account
from app.mt5.exceptions import (
    MT5ConnectionError,
    MT5MarketDataError,
    MT5OrderError,
    MT5SymbolError,
)
from app.mt5.schemas import (
    AccountInfo,
    CandleBar,
    DealInfo,
    OrderCheckResult,
    OrderExecutionResult,
    OrderRequest,
    OrderSide,
    PositionInfo,
    SymbolInfo,
    TerminalInfo,
    TickData,
    Timeframe,
    TradeMode,
)

logger = get_logger(__name__)


def _map_trade_mode(mt5: Any, raw_mode: int) -> TradeMode:
    if raw_mode == getattr(mt5, "ACCOUNT_TRADE_MODE_DEMO", 0):
        return TradeMode.DEMO
    if raw_mode == getattr(mt5, "ACCOUNT_TRADE_MODE_CONTEST", 1):
        return TradeMode.CONTEST
    return TradeMode.REAL


def _map_timeframe(mt5: Any, timeframe: Timeframe) -> int:
    if timeframe == Timeframe.H1:
        return int(getattr(mt5, "TIMEFRAME_H1", 16385))
    if timeframe == Timeframe.H4:
        return int(getattr(mt5, "TIMEFRAME_H4", 16388))
    raise MT5MarketDataError(f"Unsupported timeframe: {timeframe}")


class MT5LiveClient:
    """Windows MetaTrader5 Python adapter with lazy import and demo-safety guards."""

    def __init__(
        self,
        settings: Settings,
        *,
        timeout_ms: int = 60000,
        _mt5_module: Any | None = None,
    ) -> None:
        self._settings = settings
        self._timeout_ms = timeout_ms
        self._mt5 = _mt5_module
        self._connected = False

    def _get_mt5(self) -> Any:
        if self._mt5 is not None:
            return self._mt5
        try:
            import MetaTrader5 as mt5  # type: ignore[import-not-found]
        except ImportError as exc:
            logger.error("mt5_package_unavailable")
            raise MT5ConnectionError(
                "Official MetaTrader5 package is not installed in this environment"
            ) from exc
        self._mt5 = mt5
        return self._mt5

    def _require_connected(self) -> Any:
        if not self._connected or self._mt5 is None:
            raise MT5ConnectionError("MT5 live client is not connected")
        return self._mt5

    def connect(self) -> bool:
        validate_credentials(self._settings)
        mt5 = self._get_mt5()

        initialized = mt5.initialize(
            login=self._settings.mt5_login,
            password=self._settings.mt5_password,
            server=self._settings.mt5_server,
            timeout=self._timeout_ms,
        )
        if not initialized:
            err = mt5.last_error()
            logger.error("mt5_initialize_failed", extra={"last_error": str(err)})
            raise MT5ConnectionError(f"MT5 initialization failed: {err}")

        self._connected = True
        try:
            terminal = self.get_terminal_info()
            account = self.get_account_info()
            validate_demo_account(self._settings, terminal, account)
        except Exception:
            self.disconnect()
            raise

        logger.info("mt5_live_connected", extra={"login": account.login, "server": account.server})
        return True

    def disconnect(self) -> None:
        if self._mt5 is not None and self._connected:
            try:
                self._mt5.shutdown()
            finally:
                self._connected = False
                logger.info("mt5_live_disconnected")

    def reconnect(self, max_attempts: int = 3) -> bool:
        self.disconnect()
        last_error: Exception | None = None
        for attempt in range(1, max_attempts + 1):
            try:
                logger.info(
                    "mt5_live_reconnect_attempt",
                    extra={"attempt": attempt, "max_attempts": max_attempts},
                )
                return self.connect()
            except MT5ConnectionError as exc:
                last_error = exc
                logger.warning(
                    "mt5_live_reconnect_failed",
                    extra={"attempt": attempt, "error": str(exc)},
                )

        raise MT5ConnectionError(
            f"Failed to reconnect to MT5 after {max_attempts} attempts"
        ) from last_error

    def is_connected(self) -> bool:
        return self._connected

    def get_terminal_info(self) -> TerminalInfo:
        mt5 = self._require_connected()
        raw = mt5.terminal_info()
        if raw is None:
            err = mt5.last_error()
            logger.error("mt5_terminal_info_failed", extra={"last_error": str(err)})
            raise MT5ConnectionError(f"Unable to retrieve terminal info: {err}")

        return TerminalInfo(
            connected=bool(raw.connected),
            trade_allowed=bool(raw.trade_allowed),
            name=getattr(raw, "name", None),
            build=getattr(raw, "build", None),
            path=getattr(raw, "path", None),
        )

    def get_account_info(self) -> AccountInfo:
        mt5 = self._require_connected()
        raw = mt5.account_info()
        if raw is None:
            err = mt5.last_error()
            logger.error("mt5_account_info_failed", extra={"last_error": str(err)})
            raise MT5ConnectionError(f"Unable to retrieve account info: {err}")

        return AccountInfo(
            login=int(raw.login),
            server=str(raw.server),
            trade_mode=_map_trade_mode(mt5, int(raw.trade_mode)),
            balance=float(raw.balance),
            equity=float(raw.equity),
            margin=float(raw.margin),
            margin_free=float(raw.margin_free),
            currency=str(raw.currency),
            leverage=int(raw.leverage),
            trade_allowed=bool(raw.trade_allowed),
            trade_expert=bool(raw.trade_expert),
        )

    def get_positions(self, symbol: str | None = None) -> list[PositionInfo]:
        mt5 = self._require_connected()
        raw_positions = mt5.positions_get(symbol=symbol) if symbol else mt5.positions_get()
        if raw_positions is None:
            err = mt5.last_error()
            logger.error("mt5_positions_get_failed", extra={"last_error": str(err)})
            raise MT5ConnectionError(f"Unable to retrieve positions: {err}")

        results: list[PositionInfo] = []
        for pos in raw_positions:
            pos_type = "BUY" if getattr(pos, "type", 0) == 0 else "SELL"
            results.append(
                PositionInfo(
                    ticket=int(pos.ticket),
                    symbol=str(pos.symbol),
                    volume=float(pos.volume),
                    type=pos_type,
                    price_open=float(pos.price_open),
                    sl=float(pos.sl) if getattr(pos, "sl", 0.0) else None,
                    tp=float(pos.tp) if getattr(pos, "tp", 0.0) else None,
                    profit=float(pos.profit),
                )
            )
        return results

    def list_symbols(self) -> list[str]:
        mt5 = self._require_connected()
        raw_symbols = mt5.symbols_get()
        if raw_symbols is None:
            err = mt5.last_error()
            logger.error("mt5_symbols_get_failed", extra={"last_error": str(err)})
            raise MT5SymbolError(f"Unable to list MT5 symbols: {err}")
        names = [str(sym.name) for sym in raw_symbols]
        logger.info("mt5_symbols_listed", extra={"count": len(names)})
        return names

    def select_symbol(self, symbol: str) -> bool:
        mt5 = self._require_connected()
        selected = bool(mt5.symbol_select(symbol, True))
        if not selected:
            err = mt5.last_error()
            logger.error(
                "mt5_symbol_select_failed",
                extra={"symbol": symbol, "last_error": str(err)},
            )
            raise MT5SymbolError(f"Failed to select symbol '{symbol}': {err}")
        logger.info("mt5_symbol_selected", extra={"symbol": symbol})
        return True

    def get_symbol_info(self, symbol: str) -> SymbolInfo:
        mt5 = self._require_connected()
        raw = mt5.symbol_info(symbol)
        if raw is None:
            err = mt5.last_error()
            logger.error(
                "mt5_symbol_info_failed",
                extra={"symbol": symbol, "last_error": str(err)},
            )
            raise MT5SymbolError(f"Symbol info unavailable for '{symbol}': {err}")

        return SymbolInfo(
            name=str(raw.name),
            digits=int(raw.digits),
            point=float(raw.point),
            contract_size=float(raw.trade_contract_size),
            volume_min=float(raw.volume_min),
            volume_max=float(raw.volume_max),
            volume_step=float(raw.volume_step),
            spread=int(raw.spread),
            trade_allowed=bool(getattr(raw, "trade_mode", 1) != 0),
        )

    def get_market_tick(self, symbol: str) -> TickData:
        mt5 = self._require_connected()
        raw = mt5.symbol_info_tick(symbol)
        if raw is None:
            err = mt5.last_error()
            logger.error(
                "mt5_tick_fetch_failed",
                extra={"symbol": symbol, "last_error": str(err)},
            )
            raise MT5MarketDataError(f"Unable to fetch tick for '{symbol}': {err}")

        info = self.get_symbol_info(symbol)
        spread_points = round((float(raw.ask) - float(raw.bid)) / info.point) if info.point else 0
        return TickData(
            symbol=symbol,
            bid=float(raw.bid),
            ask=float(raw.ask),
            spread_points=spread_points,
            timestamp_utc=datetime.fromtimestamp(int(raw.time), tz=UTC),
        )

    def get_historical_rates(
        self,
        symbol: str,
        timeframe: Timeframe,
        count: int,
    ) -> list[CandleBar]:
        mt5 = self._require_connected()
        if count <= 0:
            raise MT5MarketDataError("Candle count must be positive")
        mt5_tf = _map_timeframe(mt5, timeframe)
        rates = mt5.copy_rates_from_pos(symbol, mt5_tf, 0, count)
        if rates is None:
            err = mt5.last_error()
            logger.error(
                "mt5_rates_fetch_failed",
                extra={"symbol": symbol, "timeframe": timeframe.value, "last_error": str(err)},
            )
            raise MT5MarketDataError(
                f"Unable to fetch {timeframe.value} rates for '{symbol}': {err}"
            )

        bars: list[CandleBar] = []
        for row in rates:
            bars.append(
                CandleBar(
                    symbol=symbol,
                    timeframe=timeframe,
                    timestamp_utc=datetime.fromtimestamp(int(row["time"]), tz=UTC),
                    open=float(row["open"]),
                    high=float(row["high"]),
                    low=float(row["low"]),
                    close=float(row["close"]),
                    tick_volume=int(row["tick_volume"]),
                    spread=int(row["spread"]),
                )
            )
        logger.info(
            "mt5_rates_fetched",
            extra={"symbol": symbol, "timeframe": timeframe.value, "count": len(bars)},
        )
        return bars

    def _build_mt5_order_payload(self, mt5: Any, request: OrderRequest) -> dict[str, Any]:
        order_type = (
            getattr(mt5, "ORDER_TYPE_BUY", 0)
            if request.side == OrderSide.BUY
            else getattr(mt5, "ORDER_TYPE_SELL", 1)
        )
        return {
            "action": getattr(mt5, "TRADE_ACTION_DEAL", 1),
            "symbol": request.symbol,
            "volume": request.volume,
            "type": order_type,
            "price": request.price,
            "sl": request.stop_loss,
            "tp": request.take_profit,
            "deviation": request.deviation_points,
            "type_time": getattr(mt5, "ORDER_TIME_GTC", 0),
            "type_filling": getattr(mt5, "ORDER_FILLING_IOC", 1),
            "comment": request.idempotency_key[:31],
        }

    def check_order(self, request: OrderRequest) -> OrderCheckResult:
        mt5 = self._require_connected()
        payload = self._build_mt5_order_payload(mt5, request)
        raw = mt5.order_check(payload)
        if raw is None:
            err = mt5.last_error()
            logger.error("mt5_order_check_error", extra={"last_error": str(err)})
            raise MT5OrderError(f"MT5 order_check failed: {err}")

        retcode = int(raw.retcode)
        valid = retcode == 0
        logger.info(
            "mt5_order_checked",
            extra={"symbol": request.symbol, "valid": valid, "retcode": retcode},
        )
        return OrderCheckResult(
            valid=valid,
            retcode=retcode,
            margin=float(getattr(raw, "margin", 0.0)),
            margin_free=float(getattr(raw, "margin_free", 0.0)),
            comment=str(getattr(raw, "comment", "")),
        )

    def send_order(self, request: OrderRequest) -> OrderExecutionResult:
        mt5 = self._require_connected()
        payload = self._build_mt5_order_payload(mt5, request)
        raw = mt5.order_send(payload)
        if raw is None:
            err = mt5.last_error()
            logger.error("mt5_order_send_none", extra={"last_error": str(err)})
            raise MT5ConnectionError(f"MT5 order_send returned None: {err}")

        retcode = int(raw.retcode)
        done_code = int(getattr(mt5, "TRADE_RETCODE_DONE", 10009))
        success = retcode == done_code
        order_id = int(raw.order) if getattr(raw, "order", 0) else None
        deal_id = int(raw.deal) if getattr(raw, "deal", 0) else None

        logger.info(
            "mt5_order_sent",
            extra={
                "symbol": request.symbol,
                "success": success,
                "retcode": retcode,
                "order_id": order_id,
                "deal_id": deal_id,
            },
        )
        return OrderExecutionResult(
            success=success,
            retcode=retcode,
            order_id=order_id,
            deal_id=deal_id,
            position_id=order_id,
            filled_volume=float(getattr(raw, "volume", 0.0)),
            filled_price=float(raw.price) if getattr(raw, "price", 0.0) else None,
            comment=str(getattr(raw, "comment", "")),
        )

    def get_deals(self, order_id: int | None = None) -> list[DealInfo]:
        mt5 = self._require_connected()
        now_utc = datetime.now(UTC)
        start_utc = datetime(now_utc.year, now_utc.month, now_utc.day, tzinfo=UTC)
        raw_deals = (
            mt5.history_deals_get(ticket=order_id)
            if order_id is not None
            else mt5.history_deals_get(start_utc, now_utc)
        )
        if raw_deals is None:
            err = mt5.last_error()
            logger.error("mt5_deals_get_failed", extra={"last_error": str(err)})
            raise MT5OrderError(f"Unable to retrieve deals: {err}")

        return [
            DealInfo(
                deal_id=int(d.ticket),
                order_id=int(d.order),
                position_id=int(d.position_id),
                symbol=str(d.symbol),
                volume=float(d.volume),
                price=float(d.price),
                profit=float(d.profit),
                comment=str(getattr(d, "comment", "")),
            )
            for d in raw_deals
        ]
