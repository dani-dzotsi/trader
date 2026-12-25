import argparse
import signal
import time
from collections.abc import Sequence

from app.core.config import Settings, get_settings
from app.core.database import create_db_engine
from app.core.logging import configure_logging, get_logger
from app.execution.manager import ExecutionManager
from app.execution.repository import TradeOrderRepository
from app.features.pipeline import FeaturePipelineService
from app.features.repository import FeatureRepository
from app.market.repository import CandleRepository
from app.market.scheduler import MarketIngestionRunner
from app.market.service import MarketDataService
from app.mt5.client import MT5Client
from app.mt5.live_client import MT5LiveClient
from app.mt5.mock_client import MT5MockClient
from app.mt5.schemas import Timeframe
from app.risk.engine import RiskEngine
from app.risk.repository import RiskRepository
from app.risk.schemas import RiskLimitsConfig
from app.services.trading_pipeline import TradingPipelineService
from app.strategies.repository import StrategyRepository
from app.strategies.service import StrategyEvaluationService
from app.strategies.trend_following import TrendFollowingH4H1Strategy

logger = get_logger(__name__)


def build_mt5_client(settings: Settings, *, live_mt5: bool) -> MT5Client:
    """Instantiate either MT5LiveClient (Windows) or MT5MockClient (Ubuntu dev)."""
    if live_mt5:
        return MT5LiveClient(settings)
    return MT5MockClient(settings)


def run_bot(
    *,
    once: bool = False,
    interval_seconds: float = 300.0,
    live_mt5: bool = False,
    authorize_trading: bool = False,
    candle_count: int = 200,
    settings: Settings | None = None,
    mt5_client: MT5Client | None = None,
) -> int:
    """Run the end-to-end ingestion, feature, strategy, risk, and execution loop."""
    cfg = settings or get_settings()
    configure_logging(log_level=cfg.log_level, app_env=cfg.app_env)

    engine = create_db_engine(cfg.database_url)
    client = mt5_client or build_mt5_client(cfg, live_mt5=live_mt5)

    stop_requested = False

    def _handle_signal(signum: int, _frame: object) -> None:
        nonlocal stop_requested
        stop_requested = True
        logger.warning("bot_shutdown_signal_received", extra={"signal": signum})

    signal.signal(signal.SIGINT, _handle_signal)
    signal.signal(signal.SIGTERM, _handle_signal)

    candle_repo = CandleRepository(engine)
    feature_repo = FeatureRepository(engine)
    strategy_repo = StrategyRepository(engine)
    risk_repo = RiskRepository(engine)
    order_repo = TradeOrderRepository(engine)

    market_service = MarketDataService(client, candle_repo)
    feature_pipeline = FeaturePipelineService(candle_repo, feature_repo)
    ingestion_runner = MarketIngestionRunner(market_service, feature_pipeline)

    strategy = TrendFollowingH4H1Strategy()
    strategy_service = StrategyEvaluationService(
        candle_repo,
        feature_repo,
        strategy_repo,
        strategy,
    )
    limits = RiskLimitsConfig(
        max_risk_per_trade=cfg.max_risk_per_trade,
        max_daily_loss=cfg.max_daily_loss,
        max_drawdown=cfg.max_drawdown,
    )
    risk_engine = RiskEngine(cfg, limits, client, risk_repo)
    exec_manager = ExecutionManager(cfg, client, order_repo)
    pipeline = TradingPipelineService(strategy_service, strategy_repo, risk_engine, exec_manager)

    logger.info(
        "bot_starting",
        extra={
            "symbol": cfg.trading_symbol,
            "live_mt5": live_mt5,
            "trading_enabled": cfg.trading_enabled,
            "authorize_trading": authorize_trading,
            "once": once,
        },
    )

    try:
        client.connect()
        resolved = market_service.resolve_symbol(cfg.trading_symbol)
        symbol = resolved.name

        while not stop_requested:
            try:
                exec_manager.reconcile_pending_orders()
                ingestion_runner.run_once(
                    symbol,
                    timeframes=(Timeframe.H4, Timeframe.H1),
                    count=candle_count,
                )
                result = pipeline.run_cycle(
                    symbol,
                    explicit_authorization=authorize_trading,
                )
                logger.info(
                    "bot_cycle_completed",
                    extra={
                        "symbol": symbol,
                        "outcome": result.outcome if result else "SKIPPED",
                        "direction": result.direction if result else "NONE",
                    },
                )
            except Exception as exc:
                logger.exception(
                    "bot_cycle_failed",
                    extra={"symbol": symbol, "error_type": type(exc).__name__},
                )
                if once:
                    return 1

            if once or stop_requested:
                break

            time.sleep(interval_seconds)

        return 0
    except Exception as exc:
        logger.exception(
            "bot_fatal_error",
            extra={"error_type": type(exc).__name__},
        )
        return 1
    finally:
        client.disconnect()
        engine.dispose()
        logger.info("bot_stopped")


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run Adaptive Forex AI trading loop")
    parser.add_argument(
        "--once",
        action="store_true",
        help="Run a single ingestion + evaluation cycle and exit",
    )
    parser.add_argument(
        "--interval-seconds",
        type=float,
        default=300.0,
        help="Seconds between cycles in continuous mode (default: 300)",
    )
    parser.add_argument(
        "--live-mt5",
        action="store_true",
        help="Use MT5LiveClient (Windows) instead of MT5MockClient",
    )
    parser.add_argument(
        "--authorize-trading",
        action="store_true",
        help="Explicitly authorize demo order submission when TRADING_ENABLED=true",
    )
    parser.add_argument(
        "--candle-count",
        type=int,
        default=200,
        help="Number of H1/H4 candles to fetch per cycle (default: 200)",
    )
    return parser.parse_args(argv)


if __name__ == "__main__":
    args = parse_args()
    raise SystemExit(
        run_bot(
            once=args.once,
            interval_seconds=args.interval_seconds,
            live_mt5=args.live_mt5,
            authorize_trading=args.authorize_trading,
            candle_count=args.candle_count,
        )
    )
