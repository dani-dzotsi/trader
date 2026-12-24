from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest

from app.core.config import Settings
from app.market.repository import CandleRepository
from app.market.service import MarketDataService
from app.market.validator import DataQualityError, validate_candles, validate_tick
from app.mt5.exceptions import MT5SymbolError
from app.mt5.live_client import MT5LiveClient
from app.mt5.mock_client import MT5MockClient
from app.mt5.schemas import CandleBar, TickData, Timeframe


def _make_settings(**overrides: object) -> Settings:
    defaults: dict[str, object] = {
        "database_url": "postgresql+psycopg://u:p@localhost:5435/db",
        "mt5_login": 12345678,
        "mt5_password": "secret",
        "mt5_server": "Exness-MT5Trial",
        "trading_mode": "demo",
        "trading_enabled": False,
    }
    defaults.update(overrides)
    return Settings(_env_file=None, **defaults)  # type: ignore[arg-type]


class _NoopRepo(CandleRepository):
    def __init__(self) -> None:
        pass


def test_symbol_resolution_exact_and_unique_prefix() -> None:
    settings = _make_settings()
    client = MT5MockClient(settings, symbols=["EURUSDm", "GBPUSDm"])
    client.connect()
    service = MarketDataService(client, _NoopRepo())

    resolved = service.resolve_symbol("EURUSD")
    assert resolved.name == "EURUSDm"


def test_symbol_resolution_fails_when_missing_or_ambiguous() -> None:
    settings = _make_settings()

    missing_client = MT5MockClient(settings, symbols=["GBPUSDm"])
    missing_client.connect()
    with pytest.raises(MT5SymbolError):
        MarketDataService(missing_client, _NoopRepo()).resolve_symbol("EURUSD")

    ambiguous_client = MT5MockClient(settings, symbols=["EURUSDm", "EURUSD.raw"])
    ambiguous_client.connect()
    with pytest.raises(MT5SymbolError):
        MarketDataService(ambiguous_client, _NoopRepo()).resolve_symbol("EURUSD")


def test_validate_tick_happy_and_sad_paths() -> None:
    now = datetime(2026, 12, 24, 12, 0, tzinfo=UTC)
    valid = TickData(
        symbol="EURUSD",
        bid=1.08500,
        ask=1.08512,
        spread_points=12,
        timestamp_utc=now - timedelta(seconds=5),
    )
    assert validate_tick(valid, max_age_seconds=60, now_utc=now) == valid

    crossed = valid.model_copy(update={"ask": 1.08490})
    with pytest.raises(DataQualityError):
        validate_tick(crossed, now_utc=now)

    stale = valid.model_copy(update={"timestamp_utc": now - timedelta(seconds=120)})
    with pytest.raises(DataQualityError):
        validate_tick(stale, max_age_seconds=60, now_utc=now)


def test_validate_candles_happy_and_sad_paths() -> None:
    t0 = datetime(2026, 12, 24, 8, 0, tzinfo=UTC)
    t1 = t0 + timedelta(hours=1)
    c0 = CandleBar(
        symbol="EURUSD",
        timeframe=Timeframe.H1,
        timestamp_utc=t0,
        open=1.0850,
        high=1.0865,
        low=1.0845,
        close=1.0860,
        tick_volume=250,
        spread=12,
    )
    c1 = c0.model_copy(update={"timestamp_utc": t1})
    assert len(validate_candles([c0, c1])) == 2

    with pytest.raises(DataQualityError):
        validate_candles([])

    with pytest.raises(DataQualityError):
        validate_candles([c1, c0])

    with pytest.raises(DataQualityError):
        validate_candles([c0, c0])

    bad_ohlc = c0.model_copy(update={"high": 1.0840})
    with pytest.raises(DataQualityError):
        validate_candles([bad_ohlc])


def test_live_client_market_data_with_fake_mt5() -> None:
    settings = _make_settings()
    ts0 = int(datetime(2026, 12, 24, 8, 0, tzinfo=UTC).timestamp())
    ts1 = int(datetime(2026, 12, 24, 9, 0, tzinfo=UTC).timestamp())

    fake_mt5 = SimpleNamespace(
        ACCOUNT_TRADE_MODE_DEMO=0,
        TIMEFRAME_H1=16385,
        TIMEFRAME_H4=16388,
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
        symbols_get=lambda: [SimpleNamespace(name="EURUSDm")],
        symbol_select=lambda _sym, _enable: True,
        symbol_info=lambda sym: SimpleNamespace(
            name=sym,
            digits=5,
            point=0.00001,
            trade_contract_size=100000.0,
            volume_min=0.01,
            volume_max=100.0,
            volume_step=0.01,
            spread=12,
            trade_mode=4,
        ),
        symbol_info_tick=lambda _sym: SimpleNamespace(bid=1.08500, ask=1.08512, time=ts1),
        copy_rates_from_pos=lambda _sym, _tf, _pos, _cnt: [
            {
                "time": ts0,
                "open": 1.0840,
                "high": 1.0855,
                "low": 1.0835,
                "close": 1.0850,
                "tick_volume": 100,
                "spread": 12,
            },
            {
                "time": ts1,
                "open": 1.0850,
                "high": 1.0865,
                "low": 1.0845,
                "close": 1.0860,
                "tick_volume": 120,
                "spread": 12,
            },
        ],
    )

    client = MT5LiveClient(settings, _mt5_module=fake_mt5)
    client.connect()
    try:
        assert client.list_symbols() == ["EURUSDm"]
        assert client.select_symbol("EURUSDm") is True
        info = client.get_symbol_info("EURUSDm")
        assert info.digits == 5
        tick = client.get_market_tick("EURUSDm")
        assert tick.spread_points == 12
        bars = client.get_historical_rates("EURUSDm", Timeframe.H1, 2)
        assert len(bars) == 2
        assert bars[0].timestamp_utc < bars[1].timestamp_utc
    finally:
        client.disconnect()
