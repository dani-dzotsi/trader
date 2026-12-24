import pytest
from pydantic import ValidationError

from app.core.config import Settings


def test_settings_defaults_and_safe_trading_flags(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://u:p@localhost:5435/db")
    monkeypatch.delenv("TRADING_ENABLED", raising=False)
    monkeypatch.delenv("TRADING_MODE", raising=False)

    cfg = Settings(_env_file=None)

    assert cfg.trading_enabled is False
    assert cfg.trading_mode == "demo"
    assert cfg.trading_symbol == "EURUSD"
    assert cfg.broker == "EXNESS"


def test_settings_allows_empty_optional_mt5_vars(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://u:p@localhost:5435/db")
    monkeypatch.setenv("MT5_LOGIN", "")
    monkeypatch.setenv("MT5_PASSWORD", "")
    monkeypatch.setenv("MT5_SERVER", "")

    cfg = Settings(_env_file=None)

    assert cfg.mt5_login is None
    assert cfg.mt5_password is None
    assert cfg.mt5_server is None


def test_settings_requires_database_url(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("DATABASE_URL", raising=False)

    with pytest.raises(ValidationError):
        Settings(_env_file=None)
