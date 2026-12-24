"""create market_candles table

Revision ID: 0001_create_market_candles
Revises:
Create Date: 2026-12-24 23:10:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0001_create_market_candles"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "market_candles",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("symbol", sa.String(length=32), nullable=False),
        sa.Column("timeframe", sa.String(length=8), nullable=False),
        sa.Column("timestamp_utc", sa.DateTime(timezone=True), nullable=False),
        sa.Column("open", sa.Numeric(precision=18, scale=6), nullable=False),
        sa.Column("high", sa.Numeric(precision=18, scale=6), nullable=False),
        sa.Column("low", sa.Numeric(precision=18, scale=6), nullable=False),
        sa.Column("close", sa.Numeric(precision=18, scale=6), nullable=False),
        sa.Column("tick_volume", sa.BigInteger(), nullable=False),
        sa.Column("spread", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "symbol",
            "timeframe",
            "timestamp_utc",
            name="uq_market_candles_symbol_tf_ts",
        ),
    )
    op.create_index("ix_market_candles_symbol", "market_candles", ["symbol"], unique=False)
    op.create_index(
        "ix_market_candles_timeframe",
        "market_candles",
        ["timeframe"],
        unique=False,
    )
    op.create_index(
        "ix_market_candles_timestamp_utc",
        "market_candles",
        ["timestamp_utc"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_market_candles_timestamp_utc", table_name="market_candles")
    op.drop_index("ix_market_candles_timeframe", table_name="market_candles")
    op.drop_index("ix_market_candles_symbol", table_name="market_candles")
    op.drop_table("market_candles")
