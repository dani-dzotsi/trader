from dataclasses import dataclass
from enum import StrEnum
from typing import Any
from uuid import uuid4

import numpy as np
import pandas as pd
from pydantic import BaseModel, ConfigDict, Field
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import brier_score_loss, log_loss, roc_auc_score
from sklearn.model_selection import TimeSeriesSplit
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from xgboost import XGBClassifier

from app.core.logging import get_logger

logger = get_logger(__name__)


class ModelType(StrEnum):
    """Supported tabular ML model families."""

    LOGISTIC_REGRESSION = "LOGISTIC_REGRESSION"
    RANDOM_FOREST = "RANDOM_FOREST"
    XGBOOST = "XGBOOST"


class TrainingConfig(BaseModel):
    """Chronological training and cost-adjusted validation parameters."""

    model_config = ConfigDict(frozen=True)

    model_type: ModelType = ModelType.LOGISTIC_REGRESSION
    n_splits: int = Field(default=3, ge=2)
    embargo_bars: int = Field(default=2, ge=0)
    reward_r: float = Field(default=2.0, gt=0.0)
    cost_r: float = Field(default=0.05, ge=0.0)
    min_probability_threshold: float = Field(default=0.55, gt=0.0, lt=1.0)
    feature_version: str = "v1.0"
    random_state: int = 42


class ValidationMetrics(BaseModel):
    """Out-of-sample chronological validation metrics."""

    model_config = ConfigDict(frozen=True)

    roc_auc: float
    brier_score: float
    log_loss_val: float
    win_rate: float
    net_expectancy: float
    oos_samples: int
    selected_trades: int


@dataclass
class TrainedCandidate:
    """Trained estimator bundle ready for registry persistence."""

    experiment_id: str
    model_type: ModelType
    feature_columns: list[str]
    metrics: ValidationMetrics
    params: dict[str, Any]
    estimator: Any
    dataset_rows: int
    n_splits: int
    feature_version: str


def _build_estimator(config: TrainingConfig) -> Any:
    if config.model_type == ModelType.LOGISTIC_REGRESSION:
        return Pipeline(
            [
                ("scaler", StandardScaler()),
                ("clf", LogisticRegression(max_iter=1000, random_state=config.random_state)),
            ]
        )
    if config.model_type == ModelType.RANDOM_FOREST:
        return RandomForestClassifier(
            n_estimators=100,
            max_depth=5,
            min_samples_leaf=5,
            random_state=config.random_state,
        )
    if config.model_type == ModelType.XGBOOST:
        return XGBClassifier(
            n_estimators=100,
            max_depth=4,
            learning_rate=0.05,
            subsample=0.8,
            colsample_bytree=0.8,
            eval_metric="logloss",
            random_state=config.random_state,
        )
    raise ValueError(f"Unsupported model_type: {config.model_type}")


def compute_cost_adjusted_metrics(
    y_true: np.ndarray,
    y_prob: np.ndarray,
    *,
    threshold: float,
    reward_r: float,
    cost_r: float,
) -> ValidationMetrics:
    """Evaluate calibration, discrimination, and simulated cost-adjusted net expectancy."""
    unique_classes = np.unique(y_true)
    roc_auc = float(roc_auc_score(y_true, y_prob)) if len(unique_classes) > 1 else 0.5
    brier = float(brier_score_loss(y_true, y_prob))
    ll = float(log_loss(y_true, np.clip(y_prob, 1e-6, 1.0 - 1e-6), labels=[0, 1]))

    selected = y_prob >= threshold
    selected_count = int(np.sum(selected))
    if selected_count == 0:
        return ValidationMetrics(
            roc_auc=round(roc_auc, 4),
            brier_score=round(brier, 4),
            log_loss_val=round(ll, 4),
            win_rate=0.0,
            net_expectancy=0.0,
            oos_samples=len(y_true),
            selected_trades=0,
        )

    selected_outcomes = y_true[selected]
    win_rate = float(np.mean(selected_outcomes))
    # Each selected trade wins +reward_r or loses -1.0R, minus transaction cost_r
    r_returns = np.where(selected_outcomes == 1, reward_r - cost_r, -1.0 - cost_r)
    net_expectancy = float(np.mean(r_returns))

    return ValidationMetrics(
        roc_auc=round(roc_auc, 4),
        brier_score=round(brier, 4),
        log_loss_val=round(ll, 4),
        win_rate=round(win_rate, 4),
        net_expectancy=round(net_expectancy, 4),
        oos_samples=len(y_true),
        selected_trades=selected_count,
    )


class ModelTrainer:
    """Leakage-safe chronological trainer using TimeSeriesSplit with embargo."""

    def train(self, dataset: pd.DataFrame, config: TrainingConfig) -> TrainedCandidate:
        if dataset.empty or "target_win" not in dataset.columns:
            raise ValueError("Dataset must be non-empty and contain 'target_win'")

        ordered = dataset.sort_values("timestamp_utc", kind="mergesort").reset_index(drop=True)
        feature_cols = sorted(
            col
            for col in ordered.columns
            if col.startswith("feat_") and pd.api.types.is_numeric_dtype(ordered[col])
        )
        if not feature_cols:
            raise ValueError("Dataset contains no numeric 'feat_*' columns")

        x_all = ordered[feature_cols].fillna(0.0).to_numpy(dtype=float)
        y_all = ordered["target_win"].to_numpy(dtype=int)

        tscv = TimeSeriesSplit(n_splits=config.n_splits, gap=config.embargo_bars)
        oos_y_true: list[np.ndarray] = []
        oos_y_prob: list[np.ndarray] = []

        for train_idx, val_idx in tscv.split(x_all):
            y_train = y_all[train_idx]
            if len(np.unique(y_train)) < 2:
                continue
            est = _build_estimator(config)
            est.fit(x_all[train_idx], y_train)
            probs = est.predict_proba(x_all[val_idx])[:, 1]
            oos_y_true.append(y_all[val_idx])
            oos_y_prob.append(probs)

        if not oos_y_true:
            raise ValueError("Unable to collect out-of-sample predictions across TimeSeriesSplit")

        y_true_cat = np.concatenate(oos_y_true)
        y_prob_cat = np.concatenate(oos_y_prob)

        metrics = compute_cost_adjusted_metrics(
            y_true_cat,
            y_prob_cat,
            threshold=config.min_probability_threshold,
            reward_r=config.reward_r,
            cost_r=config.cost_r,
        )

        final_estimator = _build_estimator(config)
        final_estimator.fit(x_all, y_all)

        exp_id = f"exp-{uuid4().hex[:12]}"
        logger.info(
            "ml_model_trained",
            extra={
                "experiment_id": exp_id,
                "model_type": config.model_type.value,
                "net_expectancy": metrics.net_expectancy,
                "brier_score": metrics.brier_score,
                "roc_auc": metrics.roc_auc,
            },
        )
        return TrainedCandidate(
            experiment_id=exp_id,
            model_type=config.model_type,
            feature_columns=feature_cols,
            metrics=metrics,
            params=config.model_dump(),
            estimator=final_estimator,
            dataset_rows=len(ordered),
            n_splits=config.n_splits,
            feature_version=config.feature_version,
        )
