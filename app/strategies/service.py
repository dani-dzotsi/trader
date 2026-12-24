from app.core.logging import get_logger
from app.features.regime import MarketRegime
from app.features.repository import FeatureRepository
from app.market.repository import CandleRepository
from app.mt5.schemas import Timeframe
from app.strategies.base import (
    DecisionOutcome,
    SignalDirection,
    StrategyContext,
    TradingStrategy,
)
from app.strategies.models import TradingDecisionRecord
from app.strategies.repository import StrategyRepository

logger = get_logger(__name__)


class StrategyEvaluationService:
    """Evaluates a trading strategy on latest H4/H1 state and logs every decision."""

    def __init__(
        self,
        candle_repo: CandleRepository,
        feature_repo: FeatureRepository,
        strategy_repo: StrategyRepository,
        strategy: TradingStrategy,
    ) -> None:
        self._candles = candle_repo
        self._features = feature_repo
        self._strategies = strategy_repo
        self._strategy = strategy

    def evaluate_latest(self, symbol: str) -> TradingDecisionRecord | None:
        """Load latest H4 regime and H1 features, evaluate strategy, and persist decision."""
        h1_candles = self._candles.get_candles(symbol, Timeframe.H1, limit=1)
        h1_features = self._features.get_latest_features(symbol, Timeframe.H1, limit=1)
        h4_regimes = self._features.get_latest_regimes(symbol, Timeframe.H4, limit=1)

        if not h1_candles or not h1_features or not h4_regimes:
            logger.warning(
                "strategy_evaluation_missing_inputs",
                extra={
                    "symbol": symbol,
                    "has_h1_candle": bool(h1_candles),
                    "has_h1_features": bool(h1_features),
                    "has_h4_regime": bool(h4_regimes),
                },
            )
            return None

        latest_candle = h1_candles[-1]
        latest_feat = h1_features[-1]
        latest_regime = h4_regimes[-1]

        context = StrategyContext(
            symbol=symbol,
            timeframe=Timeframe.H1,
            timestamp_utc=latest_feat.timestamp_utc,
            close_price=latest_candle.close,
            h4_regime=MarketRegime(latest_regime.regime),
            h1_features={
                "ema_20": latest_feat.ema_20,
                "ema_50": latest_feat.ema_50,
                "rsi_14": latest_feat.rsi_14,
                "macd": latest_feat.macd,
                "macd_signal": latest_feat.macd_signal,
                "macd_hist": latest_feat.macd_hist,
                "atr_14": latest_feat.atr_14,
                "atr_pct": latest_feat.atr_pct,
                "adx_14": latest_feat.adx_14,
                "body_range_ratio": latest_feat.body_range_ratio,
                "dist_ema_20_pct": latest_feat.dist_ema_20_pct,
                "dist_ema_50_pct": latest_feat.dist_ema_50_pct,
                "session": latest_feat.session,
                "spread": latest_feat.spread,
            },
        )

        signal = self._strategy.evaluate(context)
        outcome = (
            DecisionOutcome.HOLD
            if signal.direction == SignalDirection.HOLD
            else DecisionOutcome.CANDIDATE
        )
        return self._strategies.record_decision(signal, outcome)
