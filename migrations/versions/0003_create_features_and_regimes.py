"""create market_features and market_regimes tables

Revision ID: 0003_create_features_and_regimes
Revises: 0002_create_trade_orders
Create Date: 2026-12-24 23:30:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0003_create_features_and_regimes"
down_revision: str | Sequence[str] | None = "0002_create_trade_orders"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "market_features",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("symbol", sa.String(length=32), nullable=False),
        sa.Column("timeframe", sa.String(length=8), nullable=False),
        sa.Column("timestamp_utc", sa.DateTime(timezone=True), nullable=False),
        sa.Column("feature_version", sa.String(length=16), nullable=False),
        sa.Column("ema_20", sa.Float(), nullable=False),
        sa.Column("ema_50", sa.Float(), nullable=False),
        sa.Column("rsi_14", sa.Float(), nullable=False),
        sa.Column("macd", sa.Float(), nullable=False),
        sa.Column("macd_signal", sa.Float(), nullable=False),
        sa.Column("macd_hist", sa.Float(), nullable=False),
        sa.Column("atr_14", sa.Float(), nullable=False),
        sa.Column("atr_pct", sa.Float(), nullable=False),
        sa.Column("adx_14", sa.Float(), nullable=False),
        sa.Column("body_range_ratio", sa.Float(), nullable=False),
        sa.Column("dist_ema_20_pct", sa.Float(), nullable=False),
        sa.Column("dist_ema_50_pct", sa.Float(), nullable=False),
        sa.Column("session", sa.String(length=16), nullable=False),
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
            "feature_version",
            name="uq_market_features_sym_tf_ts_ver",
        ),
    )
    op.create_index("ix_market_features_symbol", "market_features", ["symbol"], unique=False)
    op.create_index(
        "ix_market_features_timeframe",
        "market_features",
        ["timeframe"],
        unique=False,
    )
    op.create_index(
        "ix_market_features_timestamp_utc",
        "market_features",
        ["timestamp_utc"],
        unique=False,
    )

    op.create_table(
        "market_regimes",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("symbol", sa.String(length=32), nullable=False),
        sa.Column("timeframe", sa.String(length=8), nullable=False),
        sa.Column("timestamp_utc", sa.DateTime(timezone=True), nullable=False),
        sa.Column("classifier_version", sa.String(length=16), nullable=False),
        sa.Column("regime", sa.String(length=24), nullable=False),
        sa.Column("adx_14", sa.Float(), nullable=False),
        sa.Column("atr_pct", sa.Float(), nullable=False),
        sa.Column("ema_spread_pct", sa.Float(), nullable=False),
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
            "classifier_version",
            name="uq_market_regimes_sym_tf_ts_ver",
        ),
    )
    op.create_index("ix_market_regimes_symbol", "market_regimes", ["symbol"], unique=False)
    op.create_index(
        "ix_market_regimes_timeframe",
        "market_regimes",
        ["timeframe"],
        unique=False,
    )
    op.create_index(
        "ix_market_regimes_timestamp_utc",
        "market_regimes",
        ["timestamp_utc"],
        unique=False,
    )
    op.create_index("ix_market_regimes_regime", "market_regimes", ["regime"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_market_regimes_regime", table_name="market_regimes")
    op.drop_index("ix_market_regimes_timestamp_utc", table_name="market_regimes")
    op.drop_index("ix_market_regimes_timeframe", table_name="market_regimes")
    op.drop_index("ix_market_regimes_symbol", table_name="market_regimes")
    op.drop_table("market_regimes")

    op.drop_index("ix_market_features_timestamp_utc", table_name="market_features")
    op.drop_index("ix_market_features_timeframe", table_name="market_features")
    op.drop_index("ix_market_features_symbol", table_name="market_features")
    op.drop_table("market_features")
