from datetime import UTC, datetime

import pandas as pd
from dotenv import dotenv_values
from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.database import create_db_engine
from app.execution.manager import ExecutionManager
from app.execution.models import OrderStatus, TradeOrder
from app.execution.repository import TradeOrderRepository
from app.features.models import MarketFeature, MarketRegimeRecord
from app.features.regime import MarketRegime, RegimeClassification
from app.features.repository import FeatureRepository
from app.market.models import MarketCandle
from app.market.repository import CandleRepository
from app.mt5.mock_client import MT5MockClient
from app.mt5.schemas import CandleBar, Timeframe
from app.risk.engine import RiskEngine
from app.risk.models import RiskEventRecord
from app.risk.repository import RiskRepository
from app.risk.schemas import RiskEventType, RiskLimitsConfig
from app.services.trading_pipeline import TradingPipelineService
from app.strategies.base import DecisionOutcome, SignalDirection
from app.strategies.models import TradingDecisionRecord
from app.strategies.repository import StrategyRepository
from app.strategies.service import StrategyEvaluationService
from app.strategies.trend_following import TrendFollowingH4H1Strategy


def test_end_to_end_pipeline_approves_executes_and_blocks_duplicate() -> None:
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
        trading_mode="demo",
        trading_enabled=True,
    )
    engine = create_db_engine(settings.database_url)
    test_symbol = "EURUSD_PIPE_TEST"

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

    candle_repo = CandleRepository(engine)
    feature_repo = FeatureRepository(engine)
    strategy_repo = StrategyRepository(engine)
    risk_repo = RiskRepository(engine)
    order_repo = TradeOrderRepository(engine)

    ts = datetime(2026, 12, 24, 14, 0, tzinfo=UTC)
    candle_repo.upsert_candles(
        [
            CandleBar(
                symbol=test_symbol,
                timeframe=Timeframe.H1,
                timestamp_utc=ts,
                open=1.0860,
                high=1.0875,
                low=1.0855,
                close=1.0870,
                tick_volume=200,
                spread=12,
            )
        ]
    )
    feature_repo.upsert_features(
        pd.DataFrame(
            [
                {
                    "symbol": test_symbol,
                    "timeframe": "H1",
                    "timestamp_utc": ts,
                    "feature_version": "v1.0",
                    "ema_20": 1.0860,
                    "ema_50": 1.0840,
                    "rsi_14": 55.0,
                    "macd": 0.0005,
                    "macd_signal": 0.0002,
                    "macd_hist": 0.0003,
                    "atr_14": 0.0010,
                    "atr_pct": 0.0009,
                    "adx_14": 30.0,
                    "body_range_ratio": 0.5,
                    "dist_ema_20_pct": 0.0009,
                    "dist_ema_50_pct": 0.0027,
                    "session": "OVERLAP",
                    "spread": 12,
                }
            ]
        )
    )
    feature_repo.upsert_regimes(
        [
            RegimeClassification(
                symbol=test_symbol,
                timeframe=Timeframe.H4,
                timestamp_utc=ts,
                regime=MarketRegime.TRENDING_UP,
                adx_14=30.0,
                atr_pct=0.0010,
                ema_spread_pct=0.002,
                classifier_version="v1.0",
            )
        ]
    )

    client = MT5MockClient(settings, symbols=[test_symbol])
    client.connect()

    try:
        strategy_svc = StrategyEvaluationService(
            candle_repo,
            feature_repo,
            strategy_repo,
            TrendFollowingH4H1Strategy(),
        )
        risk_engine = RiskEngine(settings, RiskLimitsConfig(), client, risk_repo)
        exec_mgr = ExecutionManager(settings, client, order_repo)
        pipeline = TradingPipelineService(strategy_svc, strategy_repo, risk_engine, exec_mgr)

        # Cycle 1: Approved and filled
        res1 = pipeline.run_cycle(test_symbol, explicit_authorization=True)
        assert res1 is not None
        assert res1.direction == SignalDirection.BUY.value
        assert res1.outcome == DecisionOutcome.ACCEPTED.value
        assert res1.risk_approved is True
        assert res1.order_status == OrderStatus.FILLED.value

        # Cycle 2: Position now open -> RiskEngine rejects duplicate position
        res2 = pipeline.run_cycle(test_symbol, explicit_authorization=True)
        assert res2 is not None
        assert res2.outcome == DecisionOutcome.REJECTED.value
        assert res2.risk_approved is False
        assert res2.order_status is None

        events = risk_repo.list_events(symbol=test_symbol)
        assert [e.event_type for e in events] == [
            RiskEventType.APPROVED.value,
            RiskEventType.REJECTED.value,
        ]
    finally:
        client.disconnect()
        _cleanup()
        engine.dispose()
