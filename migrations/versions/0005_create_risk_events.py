"""create risk_events table

Revision ID: 0005_create_risk_events
Revises: 0004_create_trading_decisions
Create Date: 2026-12-24 23:45:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0005_create_risk_events"
down_revision: str | Sequence[str] | None = "0004_create_trading_decisions"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "risk_events",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("decision_id", sa.String(length=64), nullable=True),
        sa.Column("symbol", sa.String(length=32), nullable=False),
        sa.Column("event_type", sa.String(length=24), nullable=False),
        sa.Column("reason", sa.String(length=255), nullable=False),
        sa.Column("account_equity", sa.Float(), nullable=True),
        sa.Column("daily_loss_pct", sa.Float(), nullable=True),
        sa.Column("drawdown_pct", sa.Float(), nullable=True),
        sa.Column("spread_points", sa.Integer(), nullable=True),
        sa.Column("details_json", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_risk_events_decision_id", "risk_events", ["decision_id"], unique=False)
    op.create_index("ix_risk_events_symbol", "risk_events", ["symbol"], unique=False)
    op.create_index("ix_risk_events_event_type", "risk_events", ["event_type"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_risk_events_event_type", table_name="risk_events")
    op.drop_index("ix_risk_events_symbol", table_name="risk_events")
    op.drop_index("ix_risk_events_decision_id", table_name="risk_events")
    op.drop_table("risk_events")
