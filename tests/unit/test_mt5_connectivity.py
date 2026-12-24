from types import SimpleNamespace

import pytest

from app.core.config import Settings
from app.mt5.exceptions import (
    MT5AccountMismatchError,
    MT5ConfigError,
    MT5ConnectionError,
    MT5DemoModeViolationError,
    MT5PermissionError,
)
from app.mt5.live_client import MT5LiveClient
from app.mt5.mock_client import MT5MockClient
from app.mt5.schemas import AccountInfo, PositionInfo, TerminalInfo, TradeMode


def _make_settings(**overrides: object) -> Settings:
    defaults: dict[str, object] = {
        "database_url": "postgresql+psycopg://u:p@localhost:5435/db",
        "mt5_login": 12345678,
        "mt5_password": "secret-demo-password",
        "mt5_server": "Exness-MT5Trial",
        "trading_mode": "demo",
        "trading_enabled": False,
    }
    defaults.update(overrides)
    return Settings(_env_file=None, **defaults)  # type: ignore[arg-type]


def test_mock_client_happy_path_connect_and_disconnect() -> None:
    settings = _make_settings()
    positions = [
        PositionInfo(
            ticket=101,
            symbol="EURUSD",
            volume=0.1,
            type="BUY",
            price_open=1.085,
            sl=1.082,
            tp=1.091,
            profit=12.5,
        )
    ]
    client = MT5MockClient(settings, positions=positions)

    assert client.connect() is True
    assert client.is_connected() is True
    assert client.get_terminal_info().connected is True
    assert client.get_account_info().trade_mode == TradeMode.DEMO
    assert len(client.get_positions("EURUSD")) == 1
    assert len(client.get_positions("GBPUSD")) == 0

    client.disconnect()
    assert client.is_connected() is False


def test_missing_credentials_raise_config_error() -> None:
    settings = _make_settings(mt5_login=None, mt5_password=None, mt5_server=None)
    client = MT5MockClient(settings)

    with pytest.raises(MT5ConfigError):
        client.connect()
    assert client.is_connected() is False


def test_init_failure_raises_connection_error() -> None:
    settings = _make_settings()
    client = MT5MockClient(settings, fail_attempts=1)

    with pytest.raises(MT5ConnectionError):
        client.connect()
    assert client.is_connected() is False


def test_real_account_rejected_in_demo_mode_and_disconnected() -> None:
    settings = _make_settings(trading_mode="demo")
    real_account = AccountInfo(
        login=12345678,
        server="Exness-MT5Real",
        trade_mode=TradeMode.REAL,
        balance=5000.0,
        equity=5000.0,
        margin=0.0,
        margin_free=5000.0,
        currency="USD",
        leverage=200,
        trade_allowed=True,
        trade_expert=True,
    )
    client = MT5MockClient(settings, account_info=real_account)

    with pytest.raises(MT5DemoModeViolationError):
        client.connect()
    assert client.is_connected() is False


def test_login_or_server_mismatch_rejected() -> None:
    settings = _make_settings(mt5_login=99999999)
    client = MT5MockClient(
        settings,
        account_info=AccountInfo(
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
        ),
    )

    with pytest.raises(MT5AccountMismatchError):
        client.connect()
    assert client.is_connected() is False


def test_disabled_permissions_rejected() -> None:
    settings = _make_settings()
    client = MT5MockClient(
        settings,
        terminal_info=TerminalInfo(connected=True, trade_allowed=False),
    )

    with pytest.raises(MT5PermissionError):
        client.connect()
    assert client.is_connected() is False


def test_reconnect_succeeds_after_transient_failures() -> None:
    settings = _make_settings()
    client = MT5MockClient(settings, fail_attempts=2)

    assert client.reconnect(max_attempts=3) is True
    assert client.is_connected() is True


def test_reconnect_fails_when_attempts_exhausted() -> None:
    settings = _make_settings()
    client = MT5MockClient(settings, fail_attempts=5)

    with pytest.raises(MT5ConnectionError):
        client.reconnect(max_attempts=3)
    assert client.is_connected() is False


def test_live_client_with_fake_mt5_module() -> None:
    settings = _make_settings()
    state = {"shutdown_called": False}

    fake_mt5 = SimpleNamespace(
        ACCOUNT_TRADE_MODE_DEMO=0,
        ACCOUNT_TRADE_MODE_CONTEST=1,
        ACCOUNT_TRADE_MODE_REAL=2,
        initialize=lambda **_kwargs: True,
        shutdown=lambda: state.__setitem__("shutdown_called", True),
        last_error=lambda: (0, "OK"),
        terminal_info=lambda: SimpleNamespace(
            connected=True,
            trade_allowed=True,
            name="MetaTrader 5",
            build=4200,
            path="C:/Program Files/MetaTrader 5",
        ),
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
        positions_get=lambda **_kwargs: (),
    )

    client = MT5LiveClient(settings, _mt5_module=fake_mt5)
    assert client.connect() is True
    assert client.get_account_info().login == 12345678
    assert client.get_positions() == []

    client.disconnect()
    assert state["shutdown_called"] is True
    assert client.is_connected() is False
