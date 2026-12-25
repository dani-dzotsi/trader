from pathlib import Path

import joblib
from pydantic import BaseModel, ConfigDict

from app.core.logging import get_logger
from app.ml.models import MLModelRecord, ModelStatus
from app.ml.repository import MLRegistryRepository
from app.ml.trainer import TrainedCandidate

logger = get_logger(__name__)


class PromotionDecision(BaseModel):
    """Result of comparing a Challenger model against the current Champion."""

    model_config = ConfigDict(frozen=True)

    promoted: bool
    model_name: str
    candidate_version: str
    previous_champion_version: str | None = None
    reason: str


class ModelRegistryService:
    """Manages artifact persistence, Champion/Challenger promotion, and rollback."""

    def __init__(
        self,
        repository: MLRegistryRepository,
        artifact_dir: str | Path = "models/artifacts",
    ) -> None:
        self._repo = repository
        self._artifact_dir = Path(artifact_dir)
        self._artifact_dir.mkdir(parents=True, exist_ok=True)

    def register_candidate(
        self,
        *,
        model_name: str,
        version: str,
        candidate: TrainedCandidate,
    ) -> MLModelRecord:
        self._repo.record_experiment(
            experiment_id=candidate.experiment_id,
            model_type=candidate.model_type.value,
            feature_version=candidate.feature_version,
            dataset_rows=candidate.dataset_rows,
            n_splits=candidate.n_splits,
            metrics=candidate.metrics.model_dump(),
            params=candidate.params,
        )

        artifact_path = self._artifact_dir / f"{model_name}_{version}.joblib"
        joblib.dump(candidate.estimator, artifact_path)

        return self._repo.register_model(
            model_name=model_name,
            version=version,
            model_type=candidate.model_type.value,
            status=ModelStatus.CANDIDATE,
            artifact_path=str(artifact_path),
            feature_columns=candidate.feature_columns,
            net_expectancy=candidate.metrics.net_expectancy,
            brier_score=candidate.metrics.brier_score,
            roc_auc=candidate.metrics.roc_auc,
            win_rate=candidate.metrics.win_rate,
            experiment_id=candidate.experiment_id,
        )

    def evaluate_and_promote(
        self,
        model_name: str,
        candidate_version: str,
        *,
        max_brier_degradation: float = 0.01,
    ) -> PromotionDecision:
        candidate = self._repo.get_model_by_version(model_name, candidate_version)
        if candidate is None:
            raise KeyError(f"Candidate model {model_name}:{candidate_version} not found")

        champion = self._repo.get_champion(model_name)
        if champion is None:
            if candidate.net_expectancy <= 0.0:
                self._repo.set_model_status(model_name, candidate_version, ModelStatus.REJECTED)
                reason = (
                    f"Initial candidate net_expectancy {candidate.net_expectancy:.4f} <= 0"
                )
                logger.warning("ml_promotion_rejected", extra={"reason": reason})
                return PromotionDecision(
                    promoted=False,
                    model_name=model_name,
                    candidate_version=candidate_version,
                    reason=reason,
                )
            self._repo.set_model_status(model_name, candidate_version, ModelStatus.CHAMPION)
            logger.info(
                "ml_initial_champion_promoted",
                extra={"model_name": model_name, "version": candidate_version},
            )
            return PromotionDecision(
                promoted=True,
                model_name=model_name,
                candidate_version=candidate_version,
                reason="Promoted as initial Champion (positive out-of-sample net expectancy)",
            )

        improves_expectancy = candidate.net_expectancy > champion.net_expectancy
        brier_ok = candidate.brier_score <= champion.brier_score + max_brier_degradation

        if not (improves_expectancy and brier_ok):
            self._repo.set_model_status(model_name, candidate_version, ModelStatus.REJECTED)
            reason = (
                f"Challenger ({candidate.net_expectancy:.4f}R, brier={candidate.brier_score:.4f}) "
                f"did not beat Champion {champion.version} "
                f"({champion.net_expectancy:.4f}R, brier={champion.brier_score:.4f})"
            )
            logger.warning(
                "ml_promotion_rejected",
                extra={"model_name": model_name, "version": candidate_version},
            )
            return PromotionDecision(
                promoted=False,
                model_name=model_name,
                candidate_version=candidate_version,
                previous_champion_version=champion.version,
                reason=reason,
            )

        self._repo.set_model_status(model_name, champion.version, ModelStatus.ARCHIVED)
        self._repo.set_model_status(model_name, candidate_version, ModelStatus.CHAMPION)
        logger.info(
            "ml_challenger_promoted",
            extra={
                "model_name": model_name,
                "new_champion": candidate_version,
                "archived_champion": champion.version,
            },
        )
        return PromotionDecision(
            promoted=True,
            model_name=model_name,
            candidate_version=candidate_version,
            previous_champion_version=champion.version,
            reason=f"Promoted {candidate_version} over {champion.version}",
        )

    def rollback_to_version(self, model_name: str, target_version: str) -> MLModelRecord:
        target = self._repo.get_model_by_version(model_name, target_version)
        if target is None:
            raise KeyError(f"Target rollback version {model_name}:{target_version} not found")

        current = self._repo.get_champion(model_name)
        if current is not None and current.version != target_version:
            self._repo.set_model_status(model_name, current.version, ModelStatus.ARCHIVED)

        restored = self._repo.set_model_status(model_name, target_version, ModelStatus.CHAMPION)
        logger.warning(
            "ml_model_rolled_back",
            extra={
                "model_name": model_name,
                "restored_version": target_version,
                "previous_version": current.version if current else None,
            },
        )
        return restored
