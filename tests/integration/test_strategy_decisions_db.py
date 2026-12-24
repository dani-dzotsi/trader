from datetime import UTC, datetime

import pandas as pd
from dotenv import dotenv_values
from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.database import create_db_engine
from app.features.models import MarketFeature, MarketRegimeRecord
from app.features.regime import MarketRegime, RegimeClassification
from app.features.repository import FeatureRepository
from app.market.models import MarketCandle
from app.market.repository import CandleRepository
from app.mt5.schemas import CandleBar, Timeframe
from app.strategies.base import DecisionOutcome, SignalDirection
from app.strategies.models import TradingDecisionRecord, TradingStrategyRecord
from app.strategies.repository import StrategyRepository
from app.strategies.service import StrategyEvaluationService
from app.strategies.trend_following import TrendFollowingH4H1Strategy


def test_strategy_evaluation_persists_candidate_and_hold_decisions() -> None:
    env_values = dotenv_values(".env")
    database_url = env_values.get(
        "DATABASE_URL",
        "postgresql+psycopg://forex_user:change_me@localhost:5435/forex_ai",
    )
    settings = Settings(_env_file=None, database_url=database_url)
    engine = create_db_engine(settings.database_url)
    test_symbol = "EURUSD_STRAT_TEST"

    with Session(engine) as session:
        session.execute(
            delete(TradingDecisionRecord).where(TradingDecisionRecord.symbol == test_symbol)
        )
        session.execute(
            delete(MarketRegimeRecord).where(MarketRegimeRecord.symbol == test_symbol)
        )
        session.execute(delete(MarketFeature).where(MarketFeature.symbol == test_symbol))
        session.execute(delete(MarketCandle).where(MarketCandle.symbol == test_symbol))
        session.commit()

    candle_repo = CandleRepository(engine)
    feature_repo = FeatureRepository(engine)
    strategy_repo = StrategyRepository(engine)
    strategy = TrendFollowingH4H1Strategy()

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

    try:
        reg = strategy_repo.register_strategy(
            strategy.name,
            strategy.version,
            strategy.config.model_dump(),
        )
        assert reg.name == strategy.name

        service = StrategyEvaluationService(candle_repo, feature_repo, strategy_repo, strategy)
        buy_record = service.evaluate_latest(test_symbol)
        assert buy_record is not None
        assert buy_record.direction == SignalDirection.BUY.value
        assert buy_record.outcome == DecisionOutcome.CANDIDATE.value
        assert buy_record.feature_snapshot["rsi_14"] == 55.0

        # Now flip H4 regime to RANGING at a later timestamp -> must record HOLD
        ts2 = datetime(2026, 12, 24, 16, 0, tzinfo=UTC)
        feature_repo.upsert_regimes(
            [
                RegimeClassification(
                    symbol=test_symbol,
                    timeframe=Timeframe.H4,
                    timestamp_utc=ts2,
                    regime=MarketRegime.RANGING,
                    adx_14=15.0,
                    atr_pct=0.0010,
                    ema_spread_pct=0.0002,
                    classifier_version="v1.0",
                )
            ]
        )
        hold_record = service.evaluate_latest(test_symbol)
        assert hold_record is not None
        assert hold_record.direction == SignalDirection.HOLD.value
        assert hold_record.outcome == DecisionOutcome.HOLD.value

        decisions = strategy_repo.list_decisions(test_symbol, limit=10)
        assert len(decisions) == 2
    finally:
        with Session(engine) as session:
            session.execute(
                delete(TradingDecisionRecord).where(TradingDecisionRecord.symbol == test_symbol)
            )
            session.execute(
                delete(TradingStrategyRecord).where(TradingStrategyRecord.name == strategy.name)
            )
            session.execute(
                delete(MarketRegimeRecord).where(MarketRegimeRecord.symbol == test_symbol)
            )
            session.execute(delete(MarketFeature).where(MarketFeature.symbol == test_symbol))
            session.execute(delete(MarketCandle).where(MarketCandle.symbol == test_symbol))
            session.commit()
        engine.dispose()
