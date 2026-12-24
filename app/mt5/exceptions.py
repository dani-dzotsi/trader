class MT5Error(Exception):
    """Base exception for all MetaTrader 5 integration errors."""


class MT5ConfigError(MT5Error):
    """Raised when required MT5 credentials or configuration are missing."""


class MT5ConnectionError(MT5Error):
    """Raised when terminal initialization, communication, or reconnect fails."""


class MT5DemoModeViolationError(MT5Error):
    """Raised when a non-demo account is detected while demo mode is enforced."""


class MT5AccountMismatchError(MT5Error):
    """Raised when the connected account login or server does not match configuration."""


class MT5PermissionError(MT5Error):
    """Raised when terminal or account trading permissions are disabled."""


class MT5SymbolError(MT5Error):
    """Raised when symbol discovery, resolution, or selection fails."""


class MT5MarketDataError(MT5Error):
    """Raised when retrieving ticks or historical candles from MT5 fails."""


class MT5OrderError(MT5Error):
    """Raised when order validation or submission to MT5 fails."""
