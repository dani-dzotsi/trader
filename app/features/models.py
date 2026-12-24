from datetime import datetime

from sqlalchemy import BigInteger, DateTime, Float, Integer, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.market.models import Base


class MarketFeature(Base):
    """Persisted causal technical indicator and market feature snapshot."""

    __tablename__ = "market_features"
    __table_args__ = (
        UniqueConstraint(
            "symbol",
            "timeframe",
            "timestamp_utc",
            "feature_version",
            name="uq_market_features_sym_tf_ts_ver",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    symbol: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    timeframe: Mapped[str] = mapped_column(String(8), nullable=False, index=True)
    timestamp_utc: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        index=True,
    )
    feature_version: Mapped[str] = mapped_column(String(16), nullable=False)
    ema_20: Mapped[float] = mapped_column(Float, nullable=False)
    ema_50: Mapped[float] = mapped_column(Float, nullable=False)
    rsi_14: Mapped[float] = mapped_column(Float, nullable=False)
    macd: Mapped[float] = mapped_column(Float, nullable=False)
    macd_signal: Mapped[float] = mapped_column(Float, nullable=False)
    macd_hist: Mapped[float] = mapped_column(Float, nullable=False)
    atr_14: Mapped[float] = mapped_column(Float, nullable=False)
    atr_pct: Mapped[float] = mapped_column(Float, nullable=False)
    adx_14: Mapped[float] = mapped_column(Float, nullable=False)
    body_range_ratio: Mapped[float] = mapped_column(Float, nullable=False)
    dist_ema_20_pct: Mapped[float] = mapped_column(Float, nullable=False)
    dist_ema_50_pct: Mapped[float] = mapped_column(Float, nullable=False)
    session: Mapped[str] = mapped_column(String(16), nullable=False)
    spread: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )


class MarketRegimeRecord(Base):
    """Persisted market regime classification snapshot."""

    __tablename__ = "market_regimes"
    __table_args__ = (
        UniqueConstraint(
            "symbol",
            "timeframe",
            "timestamp_utc",
            "classifier_version",
            name="uq_market_regimes_sym_tf_ts_ver",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    symbol: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    timeframe: Mapped[str] = mapped_column(String(8), nullable=False, index=True)
    timestamp_utc: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        index=True,
    )
    classifier_version: Mapped[str] = mapped_column(String(16), nullable=False)
    regime: Mapped[str] = mapped_column(String(24), nullable=False, index=True)
    adx_14: Mapped[float] = mapped_column(Float, nullable=False)
    atr_pct: Mapped[float] = mapped_column(Float, nullable=False)
    ema_spread_pct: Mapped[float] = mapped_column(Float, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
