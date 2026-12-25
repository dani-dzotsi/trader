from datetime import UTC, datetime
from typing import Any

from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from app.core.logging import get_logger
from app.ml.models import MLExperimentRecord, MLModelRecord, ModelStatus

logger = get_logger(__name__)


class MLRegistryRepository:
    """PostgreSQL repository for ML experiments and versioned models."""

    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def record_experiment(
        self,
        *,
        experiment_id: str,
        model_type: str,
        feature_version: str,
        dataset_rows: int,
        n_splits: int,
        metrics: dict[str, Any],
        params: dict[str, Any],
    ) -> MLExperimentRecord:
        record = MLExperimentRecord(
            experiment_id=experiment_id,
            model_type=model_type,
            feature_version=feature_version,
            dataset_rows=dataset_rows,
            n_splits=n_splits,
            metrics_json=metrics,
            params_json=params,
        )
        with Session(self._engine) as session:
            session.add(record)
            session.commit()
            session.refresh(record)
        logger.info(
            "ml_experiment_recorded",
            extra={"experiment_id": experiment_id, "model_type": model_type},
        )
        return record

    def register_model(
        self,
        *,
        model_name: str,
        version: str,
        model_type: str,
        status: ModelStatus,
        artifact_path: str,
        feature_columns: list[str],
        net_expectancy: float,
        brier_score: float,
        roc_auc: float,
        win_rate: float,
        experiment_id: str,
    ) -> MLModelRecord:
        record = MLModelRecord(
            model_name=model_name,
            version=version,
            model_type=model_type,
            status=status.value,
            artifact_path=artifact_path,
            feature_columns=feature_columns,
            net_expectancy=net_expectancy,
            brier_score=brier_score,
            roc_auc=roc_auc,
            win_rate=win_rate,
            experiment_id=experiment_id,
            promoted_at=datetime.now(UTC) if status == ModelStatus.CHAMPION else None,
        )
        with Session(self._engine) as session:
            session.add(record)
            session.commit()
            session.refresh(record)
        logger.info(
            "ml_model_registered",
            extra={"model_name": model_name, "version": version, "status": status.value},
        )
        return record

    def get_champion(self, model_name: str) -> MLModelRecord | None:
        stmt = select(MLModelRecord).where(
            MLModelRecord.model_name == model_name,
            MLModelRecord.status == ModelStatus.CHAMPION.value,
        )
        with Session(self._engine) as session:
            return session.scalar(stmt)

    def get_model_by_version(self, model_name: str, version: str) -> MLModelRecord | None:
        stmt = select(MLModelRecord).where(
            MLModelRecord.model_name == model_name,
            MLModelRecord.version == version,
        )
        with Session(self._engine) as session:
            return session.scalar(stmt)

    def set_model_status(
        self,
        model_name: str,
        version: str,
        status: ModelStatus,
    ) -> MLModelRecord:
        with Session(self._engine) as session:
            record = session.scalar(
                select(MLModelRecord).where(
                    MLModelRecord.model_name == model_name,
                    MLModelRecord.version == version,
                )
            )
            if record is None:
                raise KeyError(f"Model {model_name}:{version} not found")
            record.status = status.value
            if status == ModelStatus.CHAMPION:
                record.promoted_at = datetime.now(UTC)
            session.commit()
            session.refresh(record)
        return record

    def list_models(self, model_name: str) -> list[MLModelRecord]:
        stmt = (
            select(MLModelRecord)
            .where(MLModelRecord.model_name == model_name)
            .order_by(MLModelRecord.id.asc())
        )
        with Session(self._engine) as session:
            return list(session.scalars(stmt))
