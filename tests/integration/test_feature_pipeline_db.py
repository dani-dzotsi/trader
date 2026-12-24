from dotenv import dotenv_values
from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.database import create_db_engine
from app.features.models import MarketFeature, MarketRegimeRecord
from app.features.pipeline import FeaturePipelineService
from app.features.repository import FeatureRepository
from app.market.models import MarketCandle
from app.market.repository import CandleRepository
from app.market.scheduler import MarketIngestionRunner
from app.market.service import MarketDataService
from app.mt5.mock_client import MT5MockClient
from app.mt5.schemas import Timeframe


def test_feature_pipeline_and_ingestion_runner_idempotent() -> None:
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
    test_symbol = "EURUSD_FEAT_TEST"

    with Session(engine) as session:
        session.execute(delete(MarketRegimeRecord).where(MarketRegimeRecord.symbol == test_symbol))
        session.execute(delete(MarketFeature).where(MarketFeature.symbol == test_symbol))
        session.execute(delete(MarketCandle).where(MarketCandle.symbol == test_symbol))
        session.commit()

    client = MT5MockClient(settings, symbols=[test_symbol])
    client.connect()
    candle_repo = CandleRepository(engine)
    feature_repo = FeatureRepository(engine)
    market_service = MarketDataService(client, candle_repo)
    feature_pipeline = FeaturePipelineService(candle_repo, feature_repo)
    runner = MarketIngestionRunner(market_service, feature_pipeline)

    try:
        first = runner.run_once(test_symbol, timeframes=(Timeframe.H4, Timeframe.H1), count=80)
        second = runner.run_once(test_symbol, timeframes=(Timeframe.H4, Timeframe.H1), count=80)

        assert first["H1"][0] == 80
        assert first["H1"][1] > 0
        assert first["H1"][2] == first["H1"][1]

        assert second["H1"] == (0, 0, 0)
        assert second["H4"] == (0, 0, 0)

        stored_features = feature_repo.get_latest_features(test_symbol, Timeframe.H1, limit=100)
        stored_regimes = feature_repo.get_latest_regimes(test_symbol, Timeframe.H1, limit=100)
        assert len(stored_features) == first["H1"][1]
        assert len(stored_regimes) == first["H1"][2]
    finally:
        client.disconnect()
        with Session(engine) as session:
            session.execute(
                delete(MarketRegimeRecord).where(MarketRegimeRecord.symbol == test_symbol)
            )
            session.execute(delete(MarketFeature).where(MarketFeature.symbol == test_symbol))
            session.execute(delete(MarketCandle).where(MarketCandle.symbol == test_symbol))
            session.commit()
        engine.dispose()
