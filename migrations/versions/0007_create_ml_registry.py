"""create ml_experiments and ml_models tables

Revision ID: 0007_create_ml_registry
Revises: 0006_create_learning_tables
Create Date: 2026-12-25 00:05:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0007_create_ml_registry"
down_revision: str | Sequence[str] | None = "0006_create_learning_tables"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "ml_experiments",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("experiment_id", sa.String(length=64), nullable=False),
        sa.Column("model_type", sa.String(length=32), nullable=False),
        sa.Column("feature_version", sa.String(length=16), nullable=False),
        sa.Column("dataset_rows", sa.Integer(), nullable=False),
        sa.Column("n_splits", sa.Integer(), nullable=False),
        sa.Column("metrics_json", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("params_json", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("experiment_id"),
    )
    op.create_index(
        "ix_ml_experiments_experiment_id",
        "ml_experiments",
        ["experiment_id"],
        unique=True,
    )
    op.create_index(
        "ix_ml_experiments_model_type",
        "ml_experiments",
        ["model_type"],
        unique=False,
    )

    op.create_table(
        "ml_models",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("model_name", sa.String(length=64), nullable=False),
        sa.Column("version", sa.String(length=32), nullable=False),
        sa.Column("model_type", sa.String(length=32), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("artifact_path", sa.String(length=255), nullable=False),
        sa.Column("feature_columns", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("net_expectancy", sa.Float(), nullable=False),
        sa.Column("brier_score", sa.Float(), nullable=False),
        sa.Column("roc_auc", sa.Float(), nullable=False),
        sa.Column("win_rate", sa.Float(), nullable=False),
        sa.Column("experiment_id", sa.String(length=64), nullable=False),
        sa.Column("promoted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("model_name", "version", name="uq_ml_models_name_ver"),
    )
    op.create_index("ix_ml_models_model_name", "ml_models", ["model_name"], unique=False)
    op.create_index("ix_ml_models_status", "ml_models", ["status"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_ml_models_status", table_name="ml_models")
    op.drop_index("ix_ml_models_model_name", table_name="ml_models")
    op.drop_table("ml_models")

    op.drop_index("ix_ml_experiments_model_type", table_name="ml_experiments")
    op.drop_index("ix_ml_experiments_experiment_id", table_name="ml_experiments")
    op.drop_table("ml_experiments")
