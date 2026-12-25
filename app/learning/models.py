from datetime import datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import BigInteger, Boolean, DateTime, Float, Integer, String, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.market.models import Base


class ExitReason(StrEnum):
    """Reason a trade position closed."""

    TP_HIT = "TP_HIT"
    SL_HIT = "SL_HIT"
    MANUAL = "MANUAL"
    OTHER = "OTHER"


class TradeOutcomeRecord(Base):
    """Realized performance record for a completed trade."""

    __tablename__ = "trade_outcomes"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    decision_id: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        unique=True,
        index=True,
    )
    order_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    symbol: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    side: Mapped[str] = mapped_column(String(8), nullable=False)
    volume: Mapped[float] = mapped_column(Float, nullable=False)
    planned_entry: Mapped[float] = mapped_column(Float, nullable=False)
    actual_entry: Mapped[float] = mapped_column(Float, nullable=False)
    actual_exit: Mapped[float] = mapped_column(Float, nullable=False)
    stop_loss: Mapped[float] = mapped_column(Float, nullable=False)
    take_profit: Mapped[float] = mapped_column(Float, nullable=False)
    gross_pnl: Mapped[float] = mapped_column(Float, nullable=False)
    commission: Mapped[float] = mapped_column(Float, nullable=False)
    swap: Mapped[float] = mapped_column(Float, nullable=False)
    net_pnl: Mapped[float] = mapped_column(Float, nullable=False)
    slippage_points: Mapped[float] = mapped_column(Float, nullable=False)
    r_multiple: Mapped[float] = mapped_column(Float, nullable=False)
    holding_minutes: Mapped[int] = mapped_column(Integer, nullable=False)
    exit_reason: Mapped[str] = mapped_column(String(16), nullable=False)
    is_win: Mapped[bool] = mapped_column(Boolean, nullable=False, index=True)
    h4_regime: Mapped[str] = mapped_column(String(24), nullable=False, index=True)
    strategy_name: Mapped[str] = mapped_column(String(64), nullable=False)
    strategy_version: Mapped[str] = mapped_column(String(16), nullable=False)
    opened_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    closed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        index=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )


class TradeAnalysisRecord(Base):
    """Contextual post-trade analysis for both winning and losing trades."""

    __tablename__ = "trade_analysis"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    decision_id: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        unique=True,
        index=True,
    )
    outcome_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    is_win: Mapped[bool] = mapped_column(Boolean, nullable=False, index=True)
    r_multiple: Mapped[float] = mapped_column(Float, nullable=False)
    followed_rules: Mapped[bool] = mapped_column(Boolean, nullable=False)
    regime: Mapped[str] = mapped_column(String(24), nullable=False, index=True)
    session: Mapped[str] = mapped_column(String(16), nullable=False)
    notes_json: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
