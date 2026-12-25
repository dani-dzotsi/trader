from datetime import UTC, datetime, timedelta
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

from app.features.regime import MarketRegime
from app.ml.evaluator import MLOpportunityEvaluator
from app.ml.trainer import ModelTrainer, ModelType, TrainingConfig
from app.mt5.schemas import Timeframe
from app.strategies.base import SignalDirection, StrategySignal


def _make_chronological_dataset(rows: int = 120) -> pd.DataFrame:
    rng = np.random.default_rng(42)
    base = datetime(2026, 1, 1, 0, 0, tzinfo=UTC)
    records = []
    for idx in range(rows):
        rsi = float(rng.uniform(30.0, 70.0))
        adx = float(rng.uniform(15.0, 40.0))
        macd_hist = float(rng.normal(0.0, 0.0005))
        # Separable signal so models learn meaningful probabilities
        score = (rsi - 50.0) * 0.05 + (adx - 25.0) * 0.08 + macd_hist * 1500.0
        target = 1 if score > 0.0 else 0
        records.append(
            {
                "decision_id": f"dec-{idx}",
                "timestamp_utc": base + timedelta(hours=idx),
                "symbol": "EURUSD",
                "direction": "BUY",
                "h4_regime": "TRENDING_UP",
                "target_win": target,
                "feat_rsi_14": rsi,
                "feat_adx_14": adx,
                "feat_macd_hist": macd_hist,
            }
        )
    return pd.DataFrame(records)


def test_trainer_runs_chronological_cv_for_all_model_types() -> None:
    df = _make_chronological_dataset(120)
    trainer = ModelTrainer()

    for model_type in [
        ModelType.LOGISTIC_REGRESSION,
        ModelType.RANDOM_FOREST,
        ModelType.XGBOOST,
    ]:
        candidate = trainer.train(
            df,
            TrainingConfig(
                model_type=model_type,
                n_splits=3,
                embargo_bars=2,
                min_probability_threshold=0.55,
            ),
        )
        assert candidate.metrics.oos_samples > 0
        assert 0.0 <= candidate.metrics.brier_score <= 1.0
        assert 0.0 <= candidate.metrics.roc_auc <= 1.0
        assert candidate.feature_columns == ["feat_adx_14", "feat_macd_hist", "feat_rsi_14"]


def test_ml_opportunity_evaluator_scores_candidate_signal(tmp_path: Path) -> None:
    df = _make_chronological_dataset(120)
    trainer = ModelTrainer()
    candidate = trainer.train(df, TrainingConfig(model_type=ModelType.LOGISTIC_REGRESSION))

    artifact_path = tmp_path / "champion.joblib"
    joblib.dump(candidate.estimator, artifact_path)

    evaluator = MLOpportunityEvaluator(
        model_name="eurusd_swing",
        model_version="v1.0",
        artifact_path=artifact_path,
        feature_columns=candidate.feature_columns,
        min_probability=0.55,
    )

    signal = StrategySignal(
        decision_id="live-dec-1",
        symbol="EURUSD",
        timeframe=Timeframe.H1,
        timestamp_utc=datetime(2026, 12, 24, 14, 0, tzinfo=UTC),
        strategy_name="trend_following_h4_h1",
        strategy_version="v1.0",
        direction=SignalDirection.BUY,
        entry_price=1.0850,
        stop_loss=1.0820,
        take_profit=1.0910,
        h4_regime=MarketRegime.TRENDING_UP,
        reason="Test candidate",
        feature_snapshot={"rsi_14": 65.0, "adx_14": 35.0, "macd_hist": 0.0010},
    )

    result = evaluator.evaluate(signal)
    assert 0.0 <= result.win_probability <= 1.0
    assert result.model_version == "v1.0"
