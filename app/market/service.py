from app.core.logging import get_logger
from app.market.repository import CandleRepository
from app.market.validator import validate_candles, validate_tick
from app.mt5.client import MT5Client
from app.mt5.exceptions import MT5SymbolError
from app.mt5.schemas import SymbolInfo, TickData, Timeframe

logger = get_logger(__name__)


class MarketDataService:
    """Coordinates broker symbol resolution, market data validation, and persistence."""

    def __init__(self, mt5_client: MT5Client, repository: CandleRepository) -> None:
        self._mt5 = mt5_client
        self._repository = repository

    def resolve_symbol(self, preferred_symbol: str) -> SymbolInfo:
        """Resolve exact symbol or unique prefix match, select it, and return specifications."""
        available = self._mt5.list_symbols()
        if preferred_symbol in available:
            resolved = preferred_symbol
            logger.info("symbol_resolved_exact", extra={"symbol": resolved})
        else:
            matches = [sym for sym in available if sym.startswith(preferred_symbol)]
            if len(matches) == 1:
                resolved = matches[0]
                logger.info(
                    "symbol_resolved_by_prefix",
                    extra={"preferred": preferred_symbol, "resolved": resolved},
                )
            elif len(matches) == 0:
                logger.error(
                    "symbol_resolution_not_found",
                    extra={"preferred": preferred_symbol},
                )
                raise MT5SymbolError(f"No broker symbol found matching '{preferred_symbol}'")
            else:
                logger.error(
                    "symbol_resolution_ambiguous",
                    extra={"preferred": preferred_symbol, "matches": ",".join(matches[:5])},
                )
                raise MT5SymbolError(
                    f"Ambiguous symbol '{preferred_symbol}'; candidates: {', '.join(matches)}"
                )

        self._mt5.select_symbol(resolved)
        return self._mt5.get_symbol_info(resolved)

    def fetch_valid_tick(self, symbol: str, max_age_seconds: int = 60) -> TickData:
        """Fetch current tick and enforce data-quality and freshness checks."""
        tick = self._mt5.get_market_tick(symbol)
        return validate_tick(tick, max_age_seconds=max_age_seconds)

    def ingest_candles(self, symbol: str, timeframe: Timeframe, count: int = 100) -> int:
        """Fetch, validate, and idempotently store historical candles."""
        candles = self._mt5.get_historical_rates(symbol, timeframe, count)
        validated = validate_candles(candles)
        return self._repository.upsert_candles(validated)
