from dotenv import dotenv_values
from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.database import create_db_engine
from app.execution.models import TradeOrder
from app.features.models import MarketFeature, MarketRegimeRecord
from app.market.models import MarketCandle
from app.mt5.mock_client import MT5MockClient
from app.risk.models import RiskEventRecord
from app.strategies.models import TradingDecisionRecord
from scripts.run_bot import parse_args, run_bot


def test_parse_args_defaults_and_flags() -> None:
    default_args = parse_args([])
    assert default_args.once is False
    assert default_args.live_mt5 is False
    assert default_args.authorize_trading is False
    assert default_args.interval_seconds == 300.0

    once_args = parse_args(["--once", "--live-mt5", "--authorize-trading", "--candle-count", "100"])
    assert once_args.once is True
    assert once_args.live_mt5 is True
    assert once_args.authorize_trading is True
    assert once_args.candle_count == 100


def test_run_bot_once_executes_clean_cycle_against_postgres() -> None:
    env_values = dotenv_values(".env")
    database_url = env_values.get(
        "DATABASE_URL",
        "postgresql+psycopg://forex_user:change_me@localhost:5435/forex_ai",
    )
    test_symbol = "EURUSD_BOT_TEST"
    settings = Settings(
        _env_file=None,
        database_url=database_url,
        mt5_login=12345678,
        mt5_password="secret",
        mt5_server="Exness-MT5Trial",
        trading_mode="demo",
        trading_enabled=False,
        trading_symbol=test_symbol,
    )
    engine = create_db_engine(settings.database_url)

    def _cleanup() -> None:
        with Session(engine) as session:
            session.execute(delete(RiskEventRecord).where(RiskEventRecord.symbol == test_symbol))
            session.execute(delete(TradeOrder).where(TradeOrder.symbol == test_symbol))
            session.execute(
                delete(TradingDecisionRecord).where(TradingDecisionRecord.symbol == test_symbol)
            )
            session.execute(
                delete(MarketRegimeRecord).where(MarketRegimeRecord.symbol == test_symbol)
            )
            session.execute(delete(MarketFeature).where(MarketFeature.symbol == test_symbol))
            session.execute(delete(MarketCandle).where(MarketCandle.symbol == test_symbol))
            session.commit()

    _cleanup()
    try:
        client = MT5MockClient(settings, symbols=[test_symbol])
        exit_code = run_bot(
            once=True,
            candle_count=80,
            settings=settings,
            mt5_client=client,
        )
        assert exit_code == 0
        assert client.is_connected() is False
    finally:
        _cleanup()
        engine.dispose()
