from pathlib import Path
from typing import Any

import joblib
import numpy as np
from pydantic import BaseModel, ConfigDict

from app.core.logging import get_logger
from app.strategies.base import StrategySignal

logger = get_logger(__name__)


class OpportunityEvaluation(BaseModel):
    """ML evaluation of a strategy candidate signal."""

    model_config = ConfigDict(frozen=True)

    model_name: str
    model_version: str
    win_probability: float
    expected_net_r: float
    recommended_pass: bool


class MLOpportunityEvaluator:
    """Scores candidate signals using a promoted Champion model artifact."""

    def __init__(
        self,
        *,
        model_name: str,
        model_version: str,
        artifact_path: str | Path,
        feature_columns: list[str],
        min_probability: float = 0.55,
        reward_r: float = 2.0,
        cost_r: float = 0.05,
    ) -> None:
        self.model_name = model_name
        self.model_version = model_version
        self.feature_columns = feature_columns
        self.min_probability = min_probability
        self.reward_r = reward_r
        self.cost_r = cost_r
        self._estimator: Any = joblib.load(artifact_path)

    def evaluate(self, signal: StrategySignal) -> OpportunityEvaluation:
        row = [
            float(signal.feature_snapshot.get(col.removeprefix("feat_"), 0.0))
            for col in self.feature_columns
        ]
        x = np.array([row], dtype=float)
        prob = float(self._estimator.predict_proba(x)[0, 1])
        expected_net_r = prob * (self.reward_r - self.cost_r) + (1.0 - prob) * (-1.0 - self.cost_r)
        recommended = prob >= self.min_probability and expected_net_r > 0.0

        logger.info(
            "ml_opportunity_evaluated",
            extra={
                "decision_id": signal.decision_id,
                "model_version": self.model_version,
                "win_probability": round(prob, 4),
                "expected_net_r": round(expected_net_r, 4),
                "recommended_pass": recommended,
            },
        )
        return OpportunityEvaluation(
            model_name=self.model_name,
            model_version=self.model_version,
            win_probability=round(prob, 4),
            expected_net_r=round(expected_net_r, 4),
            recommended_pass=recommended,
        )
