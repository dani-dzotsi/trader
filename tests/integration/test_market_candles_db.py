from dotenv import dotenv_values
from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.database import create_db_engine
from app.market.models import MarketCandle
from app.market.repository import CandleRepository
from app.market.service import MarketDataService
from app.mt5.mock_client import MT5MockClient
from app.mt5.schemas import Timeframe


def test_postgres_candle_ingestion_is_idempotent() -> None:
    env_values = dotenv_values(".env")
    database_url = env_values.get(
        "DATABASE_URL",
        "postgresql+psycopg://forex_user:change_me@localhost:5435/forex_ai",
    )
    settings = Settings(
        _env_file=None,
        database_url=database_url,
        mt5_login=12345678,
        mt5_password="secret",
        mt5_server="Exness-MT5Trial",
    )
    engine = create_db_engine(settings.database_url)
    test_symbol = "EURUSD_TEST"

    with Session(engine) as session:
        session.execute(delete(MarketCandle).where(MarketCandle.symbol == test_symbol))
        session.commit()

    client = MT5MockClient(settings, symbols=[test_symbol])
    client.connect()
    repo = CandleRepository(engine)
    service = MarketDataService(client, repo)

    try:
        resolved = service.resolve_symbol(test_symbol)
        assert resolved.name == test_symbol

        inserted_first = service.ingest_candles(test_symbol, Timeframe.H1, count=5)
        inserted_second = service.ingest_candles(test_symbol, Timeframe.H1, count=5)
        inserted_h4 = service.ingest_candles(test_symbol, Timeframe.H4, count=3)

        assert inserted_first == 5
        assert inserted_second == 0
        assert inserted_h4 == 3

        h1_bars = repo.get_candles(test_symbol, Timeframe.H1, limit=10)
        assert len(h1_bars) == 5
        assert all(
            h1_bars[i].timestamp_utc < h1_bars[i + 1].timestamp_utc
            for i in range(len(h1_bars) - 1)
        )
    finally:
        client.disconnect()
        with Session(engine) as session:
            session.execute(delete(MarketCandle).where(MarketCandle.symbol == test_symbol))
            session.commit()
        engine.dispose()
