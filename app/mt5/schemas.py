from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict


class TradeMode(StrEnum):
    """Broker account trade mode."""

    DEMO = "demo"
    CONTEST = "contest"
    REAL = "real"


class Timeframe(StrEnum):
    """Supported market candle timeframes."""

    H1 = "H1"
    H4 = "H4"


class OrderSide(StrEnum):
    """Order execution direction."""

    BUY = "BUY"
    SELL = "SELL"


class TerminalInfo(BaseModel):
    """Normalized MT5 terminal status and permission metadata."""

    model_config = ConfigDict(frozen=True)

    connected: bool
    trade_allowed: bool
    name: str | None = None
    build: int | None = None
    path: str | None = None


class AccountInfo(BaseModel):
    """Normalized MT5 account state and permissions."""

    model_config = ConfigDict(frozen=True)

    login: int
    server: str
    trade_mode: TradeMode
    balance: float
    equity: float
    margin: float
    margin_free: float
    currency: str
    leverage: int
    trade_allowed: bool
    trade_expert: bool


class SymbolInfo(BaseModel):
    """Normalized broker symbol specifications."""

    model_config = ConfigDict(frozen=True)

    name: str
    digits: int
    point: float
    contract_size: float
    volume_min: float
    volume_max: float
    volume_step: float
    spread: int
    trade_allowed: bool


class TickData(BaseModel):
    """Normalized current market tick snapshot."""

    model_config = ConfigDict(frozen=True)

    symbol: str
    bid: float
    ask: float
    spread_points: int
    timestamp_utc: datetime


class CandleBar(BaseModel):
    """Normalized OHLC candle bar."""

    model_config = ConfigDict(frozen=True)

    symbol: str
    timeframe: Timeframe
    timestamp_utc: datetime
    open: float
    high: float
    low: float
    close: float
    tick_volume: int
    spread: int


class PositionInfo(BaseModel):
    """Normalized open position snapshot."""

    model_config = ConfigDict(frozen=True)

    ticket: int
    symbol: str
    volume: float
    type: str
    price_open: float
    sl: float | None = None
    tp: float | None = None
    profit: float


class OrderRequest(BaseModel):
    """Normalized order submission request."""

    model_config = ConfigDict(frozen=True)

    idempotency_key: str
    symbol: str
    side: OrderSide
    volume: float
    price: float
    stop_loss: float
    take_profit: float
    deviation_points: int = 20
    comment: str = "adaptive_forex_ai"


class OrderCheckResult(BaseModel):
    """Normalized pre-trade order_check response."""

    model_config = ConfigDict(frozen=True)

    valid: bool
    retcode: int
    margin: float
    margin_free: float
    comment: str = ""


class OrderExecutionResult(BaseModel):
    """Normalized order_send execution response."""

    model_config = ConfigDict(frozen=True)

    success: bool
    retcode: int
    order_id: int | None = None
    deal_id: int | None = None
    position_id: int | None = None
    filled_volume: float = 0.0
    filled_price: float | None = None
    comment: str = ""


class DealInfo(BaseModel):
    """Normalized broker deal record."""

    model_config = ConfigDict(frozen=True)

    deal_id: int
    order_id: int
    position_id: int
    symbol: str
    volume: float
    price: float
    profit: float
    comment: str = ""
