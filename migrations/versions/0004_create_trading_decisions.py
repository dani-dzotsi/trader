"""create trading_strategies and trading_decisions tables

Revision ID: 0004_create_trading_decisions
Revises: 0003_create_features_and_regimes
Create Date: 2026-12-24 23:40:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0004_create_trading_decisions"
down_revision: str | Sequence[str] | None = "0003_create_features_and_regimes"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "trading_strategies",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("name", sa.String(length=64), nullable=False),
        sa.Column("version", sa.String(length=16), nullable=False),
        sa.Column("config_json", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("name", "version", name="uq_trading_strategies_name_ver"),
    )
    op.create_index("ix_trading_strategies_name", "trading_strategies", ["name"], unique=False)

    op.create_table(
        "trading_decisions",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("decision_id", sa.String(length=64), nullable=False),
        sa.Column("timestamp_utc", sa.DateTime(timezone=True), nullable=False),
        sa.Column("symbol", sa.String(length=32), nullable=False),
        sa.Column("timeframe", sa.String(length=8), nullable=False),
        sa.Column("strategy_name", sa.String(length=64), nullable=False),
        sa.Column("strategy_version", sa.String(length=16), nullable=False),
        sa.Column("direction", sa.String(length=8), nullable=False),
        sa.Column("outcome", sa.String(length=16), nullable=False),
        sa.Column("entry_price", sa.Numeric(precision=18, scale=6), nullable=True),
        sa.Column("stop_loss", sa.Numeric(precision=18, scale=6), nullable=True),
        sa.Column("take_profit", sa.Numeric(precision=18, scale=6), nullable=True),
        sa.Column("h4_regime", sa.String(length=24), nullable=False),
        sa.Column("reason", sa.String(length=255), nullable=False),
        sa.Column("feature_snapshot", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("decision_id"),
    )
    op.create_index(
        "ix_trading_decisions_decision_id",
        "trading_decisions",
        ["decision_id"],
        unique=True,
    )
    op.create_index(
        "ix_trading_decisions_timestamp_utc",
        "trading_decisions",
        ["timestamp_utc"],
        unique=False,
    )
    op.create_index("ix_trading_decisions_symbol", "trading_decisions", ["symbol"], unique=False)
    op.create_index(
        "ix_trading_decisions_strategy_name",
        "trading_decisions",
        ["strategy_name"],
        unique=False,
    )
    op.create_index(
        "ix_trading_decisions_direction",
        "trading_decisions",
        ["direction"],
        unique=False,
    )
    op.create_index(
        "ix_trading_decisions_outcome",
        "trading_decisions",
        ["outcome"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_trading_decisions_outcome", table_name="trading_decisions")
    op.drop_index("ix_trading_decisions_direction", table_name="trading_decisions")
    op.drop_index("ix_trading_decisions_strategy_name", table_name="trading_decisions")
    op.drop_index("ix_trading_decisions_symbol", table_name="trading_decisions")
    op.drop_index("ix_trading_decisions_timestamp_utc", table_name="trading_decisions")
    op.drop_index("ix_trading_decisions_decision_id", table_name="trading_decisions")
    op.drop_table("trading_decisions")

    op.drop_index("ix_trading_strategies_name", table_name="trading_strategies")
    op.drop_table("trading_strategies")
