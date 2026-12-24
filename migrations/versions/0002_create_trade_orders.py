"""create trade_orders table

Revision ID: 0002_create_trade_orders
Revises: 0001_create_market_candles
Create Date: 2026-12-24 23:20:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0002_create_trade_orders"
down_revision: str | Sequence[str] | None = "0001_create_market_candles"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "trade_orders",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("idempotency_key", sa.String(length=64), nullable=False),
        sa.Column("symbol", sa.String(length=32), nullable=False),
        sa.Column("side", sa.String(length=8), nullable=False),
        sa.Column("volume", sa.Numeric(precision=12, scale=4), nullable=False),
        sa.Column("entry_price", sa.Numeric(precision=18, scale=6), nullable=False),
        sa.Column("stop_loss", sa.Numeric(precision=18, scale=6), nullable=False),
        sa.Column("take_profit", sa.Numeric(precision=18, scale=6), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("broker_order_id", sa.BigInteger(), nullable=True),
        sa.Column("broker_deal_id", sa.BigInteger(), nullable=True),
        sa.Column("broker_position_id", sa.BigInteger(), nullable=True),
        sa.Column("retcode", sa.Integer(), nullable=True),
        sa.Column("error_reason", sa.String(length=255), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("idempotency_key"),
    )
    op.create_index(
        "ix_trade_orders_idempotency_key",
        "trade_orders",
        ["idempotency_key"],
        unique=True,
    )
    op.create_index("ix_trade_orders_symbol", "trade_orders", ["symbol"], unique=False)
    op.create_index("ix_trade_orders_status", "trade_orders", ["status"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_trade_orders_status", table_name="trade_orders")
    op.drop_index("ix_trade_orders_symbol", table_name="trade_orders")
    op.drop_index("ix_trade_orders_idempotency_key", table_name="trade_orders")
    op.drop_table("trade_orders")
