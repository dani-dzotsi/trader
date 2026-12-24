from typing import Protocol

from app.core.config import Settings
from app.core.logging import get_logger
from app.mt5.exceptions import (
    MT5AccountMismatchError,
    MT5ConfigError,
    MT5DemoModeViolationError,
    MT5PermissionError,
)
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


class MT5Client(Protocol):
    """Broker-agnostic interface for MetaTrader 5 terminal connectivity."""

    def connect(self) -> bool: ...

    def disconnect(self) -> None: ...

    def reconnect(self, max_attempts: int = 3) -> bool: ...

    def is_connected(self) -> bool: ...

    def get_terminal_info(self) -> TerminalInfo: ...

    def get_account_info(self) -> AccountInfo: ...

    def get_positions(self, symbol: str | None = None) -> list[PositionInfo]: ...

    def list_symbols(self) -> list[str]: ...

    def select_symbol(self, symbol: str) -> bool: ...

    def get_symbol_info(self, symbol: str) -> SymbolInfo: ...

    def get_market_tick(self, symbol: str) -> TickData: ...

    def get_historical_rates(
        self,
        symbol: str,
        timeframe: Timeframe,
        count: int,
    ) -> list[CandleBar]: ...

    def check_order(self, request: OrderRequest) -> OrderCheckResult: ...

    def send_order(self, request: OrderRequest) -> OrderExecutionResult: ...

    def get_deals(self, order_id: int | None = None) -> list[DealInfo]: ...


def validate_credentials(settings: Settings) -> None:
    """Ensure required MT5 connection credentials are configured."""
    missing: list[str] = []
    if settings.mt5_login is None:
        missing.append("MT5_LOGIN")
    if not settings.mt5_password:
        missing.append("MT5_PASSWORD")
    if not settings.mt5_server:
        missing.append("MT5_SERVER")

    if missing:
        logger.error("mt5_credentials_incomplete", extra={"missing_fields": ",".join(missing)})
        raise MT5ConfigError(f"Missing required MT5 credentials: {', '.join(missing)}")


def validate_demo_account(
    settings: Settings,
    terminal: TerminalInfo,
    account: AccountInfo,
) -> None:
    """Enforce demo-only mode, account identity, and trading permissions."""
    if settings.trading_mode.lower() == "demo" and account.trade_mode != TradeMode.DEMO:
        logger.error(
            "mt5_demo_mode_violation",
            extra={"login": account.login, "trade_mode": account.trade_mode.value},
        )
        raise MT5DemoModeViolationError(
            "Only demo accounts are permitted when TRADING_MODE=demo "
            f"(got {account.trade_mode.value})"
        )

    if settings.mt5_login is not None and account.login != settings.mt5_login:
        logger.error(
            "mt5_account_login_mismatch",
            extra={"expected_login": settings.mt5_login, "actual_login": account.login},
        )
        raise MT5AccountMismatchError(
            f"Connected login {account.login} does not match configured {settings.mt5_login}"
        )

    if settings.mt5_server and account.server != settings.mt5_server:
        logger.error(
            "mt5_account_server_mismatch",
            extra={"expected_server": settings.mt5_server, "actual_server": account.server},
        )
        raise MT5AccountMismatchError(
            f"Connected server '{account.server}' does not match configured '{settings.mt5_server}'"
        )

    if not terminal.connected:
        logger.error("mt5_terminal_disconnected", extra={"login": account.login})
        raise MT5PermissionError("MT5 terminal reports disconnected state")

    if not (terminal.trade_allowed and account.trade_allowed and account.trade_expert):
        logger.error(
            "mt5_trading_permissions_disabled",
            extra={
                "terminal_trade_allowed": terminal.trade_allowed,
                "account_trade_allowed": account.trade_allowed,
                "account_trade_expert": account.trade_expert,
            },
        )
        raise MT5PermissionError(
            "Trading or automated trading permissions are disabled on terminal/account"
        )

    logger.info(
        "mt5_account_verified",
        extra={
            "login": account.login,
            "server": account.server,
            "trade_mode": account.trade_mode.value,
            "currency": account.currency,
        },
    )
