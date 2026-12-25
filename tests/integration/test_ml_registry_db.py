from pathlib import Path

from dotenv import dotenv_values
from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.database import create_db_engine
from app.ml.models import MLExperimentRecord, MLModelRecord, ModelStatus
from app.ml.registry import ModelRegistryService
from app.ml.repository import MLRegistryRepository
from app.ml.trainer import ModelTrainer, ModelType, TrainingConfig
from tests.unit.test_ml_pipeline import _make_chronological_dataset


def test_ml_registry_promotion_rejection_and_rollback(tmp_path: Path) -> None:
    env_values = dotenv_values(".env")
    database_url = env_values.get(
        "DATABASE_URL",
        "postgresql+psycopg://forex_user:change_me@localhost:5435/forex_ai",
    )
    settings = Settings(_env_file=None, database_url=database_url)
    engine = create_db_engine(settings.database_url)
    model_name = "eurusd_swing_test"

    def _cleanup() -> None:
        with Session(engine) as session:
            models = session.query(MLModelRecord).filter(
                MLModelRecord.model_name == model_name
            ).all()
            exp_ids = [m.experiment_id for m in models]
            session.execute(delete(MLModelRecord).where(MLModelRecord.model_name == model_name))
            if exp_ids:
                session.execute(
                    delete(MLExperimentRecord).where(
                        MLExperimentRecord.experiment_id.in_(exp_ids)
                    )
                )
            session.commit()

    _cleanup()

    repo = MLRegistryRepository(engine)
    registry = ModelRegistryService(repo, artifact_dir=tmp_path)
    df = _make_chronological_dataset(120)
    trainer = ModelTrainer()

    try:
        cand_v1 = trainer.train(df, TrainingConfig(model_type=ModelType.LOGISTIC_REGRESSION))
        registry.register_candidate(model_name=model_name, version="v1.0", candidate=cand_v1)
        promo_v1 = registry.evaluate_and_promote(model_name, "v1.0")
        assert promo_v1.promoted is True

        # Register a stronger challenger by boosting its net_expectancy metric in a second run
        cand_v2 = trainer.train(df, TrainingConfig(model_type=ModelType.XGBOOST))
        cand_v2.metrics = cand_v2.metrics.model_copy(
            update={
                "net_expectancy": cand_v1.metrics.net_expectancy + 0.25,
                "brier_score": cand_v1.metrics.brier_score,
            }
        )
        registry.register_candidate(model_name=model_name, version="v2.0", candidate=cand_v2)
        promo_v2 = registry.evaluate_and_promote(model_name, "v2.0")
        assert promo_v2.promoted is True
        assert promo_v2.previous_champion_version == "v1.0"

        champ = repo.get_champion(model_name)
        assert champ is not None and champ.version == "v2.0"

        # Register a worse challenger (higher win_rate but lower net_expectancy) -> rejected
        cand_v3 = trainer.train(df, TrainingConfig(model_type=ModelType.RANDOM_FOREST))
        cand_v3.metrics = cand_v3.metrics.model_copy(
            update={"win_rate": 0.99, "net_expectancy": 0.01, "brier_score": 0.30}
        )
        registry.register_candidate(model_name=model_name, version="v3.0", candidate=cand_v3)
        promo_v3 = registry.evaluate_and_promote(model_name, "v3.0")
        assert promo_v3.promoted is False
        assert repo.get_model_by_version(model_name, "v3.0").status == ModelStatus.REJECTED.value

        # Rollback from v2.0 to v1.0
        restored = registry.rollback_to_version(model_name, "v1.0")
        assert restored.status == ModelStatus.CHAMPION.value
        assert repo.get_model_by_version(model_name, "v2.0").status == ModelStatus.ARCHIVED.value
    finally:
        _cleanup()
        engine.dispose()
