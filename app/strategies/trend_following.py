from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.core.logging import get_logger
from app.features.regime import MarketRegime
from app.strategies.base import SignalDirection, StrategyContext, StrategySignal

logger = get_logger(__name__)


class TrendFollowingConfig(BaseModel):
    """Configurable parameters for TrendFollowingH4H1Strategy."""

    model_config = ConfigDict(frozen=True)

    sl_atr_multiplier: float = Field(default=1.5, gt=0.0)
    tp_atr_multiplier: float = Field(default=3.0, gt=0.0)
    rsi_buy_min: float = Field(default=40.0, ge=0.0, le=100.0)
    rsi_buy_max: float = Field(default=65.0, ge=0.0, le=100.0)
    rsi_sell_min: float = Field(default=35.0, ge=0.0, le=100.0)
    rsi_sell_max: float = Field(default=60.0, ge=0.0, le=100.0)

    @model_validator(mode="after")
    def _validate_ranges(self) -> "TrendFollowingConfig":
        if self.tp_atr_multiplier <= self.sl_atr_multiplier:
            raise ValueError("tp_atr_multiplier must be greater than sl_atr_multiplier")
        if self.rsi_buy_min >= self.rsi_buy_max:
            raise ValueError("rsi_buy_min must be less than rsi_buy_max")
        if self.rsi_sell_min >= self.rsi_sell_max:
            raise ValueError("rsi_sell_min must be less than rsi_sell_max")
        return self


class TrendFollowingH4H1Strategy:
    """Baseline H4-regime + H1-momentum swing strategy."""

    name: str = "trend_following_h4_h1"
    version: str = "v1.0"

    def __init__(self, config: TrendFollowingConfig | None = None) -> None:
        self.config = config or TrendFollowingConfig()

    def _hold_signal(self, context: StrategyContext, reason: str) -> StrategySignal:
        logger.info(
            "strategy_hold_signal",
            extra={
                "symbol": context.symbol,
                "strategy": self.name,
                "h4_regime": context.h4_regime.value,
                "reason": reason,
            },
        )
        return StrategySignal(
            symbol=context.symbol,
            timeframe=context.timeframe,
            timestamp_utc=context.timestamp_utc,
            strategy_name=self.name,
            strategy_version=self.version,
            direction=SignalDirection.HOLD,
            h4_regime=context.h4_regime,
            reason=reason,
            feature_snapshot=dict(context.h1_features),
        )

    def evaluate(self, context: StrategyContext) -> StrategySignal:
        """Evaluate H4 regime and H1 technical indicators to emit BUY, SELL, or HOLD."""
        f = context.h1_features
        atr_14 = float(f.get("atr_14", 0.0))
        if atr_14 <= 0.0:
            return self._hold_signal(context, "Invalid or non-positive ATR_14")

        ema_20 = float(f["ema_20"])
        ema_50 = float(f["ema_50"])
        macd_hist = float(f["macd_hist"])
        rsi_14 = float(f["rsi_14"])
        entry = context.close_price

        if context.h4_regime == MarketRegime.TRENDING_UP:
            if (
                ema_20 > ema_50
                and macd_hist > 0.0
                and self.config.rsi_buy_min <= rsi_14 <= self.config.rsi_buy_max
            ):
                sl = round(entry - self.config.sl_atr_multiplier * atr_14, 6)
                tp = round(entry + self.config.tp_atr_multiplier * atr_14, 6)
                logger.info(
                    "strategy_buy_candidate",
                    extra={
                        "symbol": context.symbol,
                        "entry": entry,
                        "sl": sl,
                        "tp": tp,
                    },
                )
                return StrategySignal(
                    symbol=context.symbol,
                    timeframe=context.timeframe,
                    timestamp_utc=context.timestamp_utc,
                    strategy_name=self.name,
                    strategy_version=self.version,
                    direction=SignalDirection.BUY,
                    entry_price=entry,
                    stop_loss=sl,
                    take_profit=tp,
                    h4_regime=context.h4_regime,
                    reason="H4 TRENDING_UP aligned with H1 EMA/MACD/RSI bullish confirmation",
                    feature_snapshot=dict(f),
                )
            return self._hold_signal(context, "H4 TRENDING_UP without H1 bullish confirmation")

        if context.h4_regime == MarketRegime.TRENDING_DOWN:
            if (
                ema_20 < ema_50
                and macd_hist < 0.0
                and self.config.rsi_sell_min <= rsi_14 <= self.config.rsi_sell_max
            ):
                sl = round(entry + self.config.sl_atr_multiplier * atr_14, 6)
                tp = round(entry - self.config.tp_atr_multiplier * atr_14, 6)
                logger.info(
                    "strategy_sell_candidate",
                    extra={
                        "symbol": context.symbol,
                        "entry": entry,
                        "sl": sl,
                        "tp": tp,
                    },
                )
                return StrategySignal(
                    symbol=context.symbol,
                    timeframe=context.timeframe,
                    timestamp_utc=context.timestamp_utc,
                    strategy_name=self.name,
                    strategy_version=self.version,
                    direction=SignalDirection.SELL,
                    entry_price=entry,
                    stop_loss=sl,
                    take_profit=tp,
                    h4_regime=context.h4_regime,
                    reason="H4 TRENDING_DOWN aligned with H1 EMA/MACD/RSI bearish confirmation",
                    feature_snapshot=dict(f),
                )
            return self._hold_signal(context, "H4 TRENDING_DOWN without H1 bearish confirmation")

        return self._hold_signal(
            context,
            f"H4 regime {context.h4_regime.value} is outside trend-following scope",
        )
