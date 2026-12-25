from datetime import UTC, datetime, timedelta

from dotenv import dotenv_values
from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.database import create_db_engine
from app.features.regime import MarketRegime
from app.learning.analyzer import OutcomeAnalyzer
from app.learning.dataset import DatasetBuilder
from app.learning.models import TradeAnalysisRecord, TradeOutcomeRecord
from app.learning.observer import ClosedTradeInput, TradeObserver
from app.learning.repository import LearningRepository
from app.mt5.schemas import Timeframe
from app.strategies.base import DecisionOutcome, SignalDirection, StrategySignal
from app.strategies.models import TradingDecisionRecord
from app.strategies.repository import StrategyRepository


def test_postgres_learning_pipeline_persists_outcomes_analysis_and_dataset() -> None:
    env_values = dotenv_values(".env")
    database_url = env_values.get(
        "DATABASE_URL",
        "postgresql+psycopg://forex_user:change_me@localhost:5435/forex_ai",
    )
    settings = Settings(_env_file=None, database_url=database_url)
    engine = create_db_engine(settings.database_url)
    test_symbol = "EURUSD_LEARN_TEST"
    dec_ids = ["learn-dec-1", "learn-dec-2"]

    def _cleanup() -> None:
        with Session(engine) as session:
            session.execute(
                delete(TradeAnalysisRecord).where(TradeAnalysisRecord.decision_id.in_(dec_ids))
            )
            session.execute(
                delete(TradeOutcomeRecord).where(TradeOutcomeRecord.decision_id.in_(dec_ids))
            )
            session.execute(
                delete(TradingDecisionRecord).where(TradingDecisionRecord.decision_id.in_(dec_ids))
            )
            session.commit()

    _cleanup()

    strategy_repo = StrategyRepository(engine)
    learning_repo = LearningRepository(engine)
    observer = TradeObserver(learning_repo)
    analyzer = OutcomeAnalyzer(learning_repo)

    t0 = datetime(2026, 12, 24, 10, 0, tzinfo=UTC)
    try:
        dec1 = strategy_repo.record_decision(
            StrategySignal(
                decision_id="learn-dec-1",
                symbol=test_symbol,
                timeframe=Timeframe.H1,
                timestamp_utc=t0,
                strategy_name="trend_following_h4_h1",
                strategy_version="v1.0",
                direction=SignalDirection.BUY,
                entry_price=1.0850,
                stop_loss=1.0820,
                take_profit=1.0910,
                h4_regime=MarketRegime.TRENDING_UP,
                reason="Test win",
                feature_snapshot={"rsi_14": 55.0, "adx_14": 30.0, "session": "LONDON"},
            ),
            DecisionOutcome.ACCEPTED,
        )
        dec2 = strategy_repo.record_decision(
            StrategySignal(
                decision_id="learn-dec-2",
                symbol=test_symbol,
                timeframe=Timeframe.H1,
                timestamp_utc=t0 + timedelta(hours=4),
                strategy_name="trend_following_h4_h1",
                strategy_version="v1.0",
                direction=SignalDirection.BUY,
                entry_price=1.0880,
                stop_loss=1.0850,
                take_profit=1.0940,
                h4_regime=MarketRegime.TRENDING_UP,
                reason="Test loss",
                feature_snapshot={"rsi_14": 62.0, "adx_14": 26.0, "session": "OVERLAP"},
            ),
            DecisionOutcome.ACCEPTED,
        )

        out1 = observer.record_closed_trade(
            ClosedTradeInput(
                decision_id="learn-dec-1",
                symbol=test_symbol,
                side="BUY",
                volume=0.1,
                planned_entry=1.0850,
                actual_entry=1.0850,
                actual_exit=1.0910,
                stop_loss=1.0820,
                take_profit=1.0910,
                gross_pnl=60.0,
                commission=-0.7,
                opened_at=t0,
                closed_at=t0 + timedelta(hours=2),
                h4_regime="TRENDING_UP",
                strategy_name="trend_following_h4_h1",
                strategy_version="v1.0",
            )
        )
        out2 = observer.record_closed_trade(
            ClosedTradeInput(
                decision_id="learn-dec-2",
                symbol=test_symbol,
                side="BUY",
                volume=0.1,
                planned_entry=1.0880,
                actual_entry=1.0880,
                actual_exit=1.0850,
                stop_loss=1.0850,
                take_profit=1.0940,
                gross_pnl=-30.0,
                commission=-0.7,
                opened_at=t0 + timedelta(hours=4),
                closed_at=t0 + timedelta(hours=5),
                h4_regime="TRENDING_UP",
                strategy_name="trend_following_h4_h1",
                strategy_version="v1.0",
            )
        )

        analyzer.analyze_outcome(out1, feature_snapshot=dec1.feature_snapshot)
        analyzer.analyze_outcome(out2, feature_snapshot=dec2.feature_snapshot)

        outcomes = learning_repo.list_outcomes(symbol=test_symbol)
        summary = analyzer.compute_performance(outcomes)
        assert summary.total_trades == 2
        assert summary.wins == 1
        assert summary.losses == 1

        df = DatasetBuilder().build_realized_dataset([dec1, dec2], outcomes)
        assert len(df) == 2
        assert list(df["target_win"]) == [1, 0]
    finally:
        _cleanup()
        engine.dispose()
