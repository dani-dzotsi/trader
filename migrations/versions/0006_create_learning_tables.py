"""create trade_outcomes and trade_analysis tables

Revision ID: 0006_create_learning_tables
Revises: 0005_create_risk_events
Create Date: 2026-12-24 23:55:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0006_create_learning_tables"
down_revision: str | Sequence[str] | None = "0005_create_risk_events"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "trade_outcomes",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("decision_id", sa.String(length=64), nullable=False),
        sa.Column("order_id", sa.BigInteger(), nullable=True),
        sa.Column("symbol", sa.String(length=32), nullable=False),
        sa.Column("side", sa.String(length=8), nullable=False),
        sa.Column("volume", sa.Float(), nullable=False),
        sa.Column("planned_entry", sa.Float(), nullable=False),
        sa.Column("actual_entry", sa.Float(), nullable=False),
        sa.Column("actual_exit", sa.Float(), nullable=False),
        sa.Column("stop_loss", sa.Float(), nullable=False),
        sa.Column("take_profit", sa.Float(), nullable=False),
        sa.Column("gross_pnl", sa.Float(), nullable=False),
        sa.Column("commission", sa.Float(), nullable=False),
        sa.Column("swap", sa.Float(), nullable=False),
        sa.Column("net_pnl", sa.Float(), nullable=False),
        sa.Column("slippage_points", sa.Float(), nullable=False),
        sa.Column("r_multiple", sa.Float(), nullable=False),
        sa.Column("holding_minutes", sa.Integer(), nullable=False),
        sa.Column("exit_reason", sa.String(length=16), nullable=False),
        sa.Column("is_win", sa.Boolean(), nullable=False),
        sa.Column("h4_regime", sa.String(length=24), nullable=False),
        sa.Column("strategy_name", sa.String(length=64), nullable=False),
        sa.Column("strategy_version", sa.String(length=16), nullable=False),
        sa.Column("opened_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("closed_at", sa.DateTime(timezone=True), nullable=False),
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
        "ix_trade_outcomes_decision_id",
        "trade_outcomes",
        ["decision_id"],
        unique=True,
    )
    op.create_index("ix_trade_outcomes_symbol", "trade_outcomes", ["symbol"], unique=False)
    op.create_index("ix_trade_outcomes_is_win", "trade_outcomes", ["is_win"], unique=False)
    op.create_index("ix_trade_outcomes_h4_regime", "trade_outcomes", ["h4_regime"], unique=False)
    op.create_index("ix_trade_outcomes_closed_at", "trade_outcomes", ["closed_at"], unique=False)

    op.create_table(
        "trade_analysis",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("decision_id", sa.String(length=64), nullable=False),
        sa.Column("outcome_id", sa.BigInteger(), nullable=False),
        sa.Column("is_win", sa.Boolean(), nullable=False),
        sa.Column("r_multiple", sa.Float(), nullable=False),
        sa.Column("followed_rules", sa.Boolean(), nullable=False),
        sa.Column("regime", sa.String(length=24), nullable=False),
        sa.Column("session", sa.String(length=16), nullable=False),
        sa.Column("notes_json", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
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
        "ix_trade_analysis_decision_id",
        "trade_analysis",
        ["decision_id"],
        unique=True,
    )
    op.create_index("ix_trade_analysis_is_win", "trade_analysis", ["is_win"], unique=False)
    op.create_index("ix_trade_analysis_regime", "trade_analysis", ["regime"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_trade_analysis_regime", table_name="trade_analysis")
    op.drop_index("ix_trade_analysis_is_win", table_name="trade_analysis")
    op.drop_index("ix_trade_analysis_decision_id", table_name="trade_analysis")
    op.drop_table("trade_analysis")

    op.drop_index("ix_trade_outcomes_closed_at", table_name="trade_outcomes")
    op.drop_index("ix_trade_outcomes_h4_regime", table_name="trade_outcomes")
    op.drop_index("ix_trade_outcomes_is_win", table_name="trade_outcomes")
    op.drop_index("ix_trade_outcomes_symbol", table_name="trade_outcomes")
    op.drop_index("ix_trade_outcomes_decision_id", table_name="trade_outcomes")
    op.drop_table("trade_outcomes")
