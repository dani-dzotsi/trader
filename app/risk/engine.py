from dataclasses import dataclass
from datetime import UTC, date, datetime

from app.core.config import Settings
from app.core.logging import get_logger
from app.execution.exceptions import ExecutionValidationError
from app.execution.sizing import calculate_position_size
from app.market.validator import DataQualityError, validate_tick
from app.mt5.client import MT5Client
from app.mt5.exceptions import MT5Error
from app.mt5.schemas import TradeMode
from app.risk.repository import RiskRepository
from app.risk.schemas import RiskEvaluationResult, RiskEventType, RiskLimitsConfig
from app.strategies.base import SignalDirection, StrategySignal

logger = get_logger(__name__)


@dataclass
class RiskState:
    """Mutable intraday/drawdown tracking and emergency-stop state."""

    emergency_stop_active: bool = False
    emergency_stop_reason: str | None = None
    peak_equity: float | None = None
    daily_start_equity: float | None = None
    trading_day: date | None = None


class RiskEngine:
    """Independent, fail-closed risk authorization engine."""

    def __init__(
        self,
        settings: Settings,
        limits: RiskLimitsConfig,
        mt5_client: MT5Client,
        repository: RiskRepository,
        *,
        state: RiskState | None = None,
    ) -> None:
        self._settings = settings
        self._limits = limits
        self._mt5 = mt5_client
        self._repo = repository
        self.state = state or RiskState()

    def trigger_emergency_stop(self, reason: str, symbol: str = "SYSTEM") -> None:
        self.state.emergency_stop_active = True
        self.state.emergency_stop_reason = reason
        logger.critical("emergency_stop_triggered", extra={"reason": reason})
        self._repo.record_event(
            symbol=symbol,
            event_type=RiskEventType.EMERGENCY_STOP,
            reason=reason,
        )

    def clear_emergency_stop(self) -> None:
        self.state.emergency_stop_active = False
        self.state.emergency_stop_reason = None
        logger.warning("emergency_stop_cleared")

    def _reject(
        self,
        signal: StrategySignal,
        reason: str,
        *,
        event_type: RiskEventType = RiskEventType.REJECTED,
        checks_passed: list[str] | None = None,
        failed_check: str,
        account_equity: float | None = None,
        daily_loss_pct: float | None = None,
        drawdown_pct: float | None = None,
        spread_points: int | None = None,
    ) -> RiskEvaluationResult:
        logger.warning(
            "risk_check_rejected",
            extra={
                "decision_id": signal.decision_id,
                "symbol": signal.symbol,
                "failed_check": failed_check,
                "reason": reason,
            },
        )
        self._repo.record_event(
            symbol=signal.symbol,
            event_type=event_type,
            reason=reason,
            decision_id=signal.decision_id,
            account_equity=account_equity,
            daily_loss_pct=daily_loss_pct,
            drawdown_pct=drawdown_pct,
            spread_points=spread_points,
            details={"failed_check": failed_check},
        )
        return RiskEvaluationResult(
            approved=False,
            event_type=event_type,
            reason=reason,
            checks_passed=checks_passed or [],
            checks_failed=[failed_check],
        )

    def _update_equity_watermarks(self, equity: float, now_utc: datetime) -> tuple[float, float]:
        today = now_utc.date()
        if self.state.trading_day != today or self.state.daily_start_equity is None:
            self.state.trading_day = today
            self.state.daily_start_equity = equity
        if self.state.peak_equity is None or equity > self.state.peak_equity:
            self.state.peak_equity = equity

        daily_loss_pct = (
            max(0.0, (self.state.daily_start_equity - equity) / self.state.daily_start_equity)
            if self.state.daily_start_equity > 0
            else 0.0
        )
        drawdown_pct = (
            max(0.0, (self.state.peak_equity - equity) / self.state.peak_equity)
            if self.state.peak_equity > 0
            else 0.0
        )
        return daily_loss_pct, drawdown_pct

    def evaluate_candidate(self, signal: StrategySignal) -> RiskEvaluationResult:
        """Run all independent safety checks before authorizing trade execution."""
        passed: list[str] = []

        if signal.direction == SignalDirection.HOLD:
            return self._reject(
                signal,
                "HOLD signal cannot be executed",
                failed_check="candidate_direction",
            )
        if (
            signal.entry_price is None
            or signal.stop_loss is None
            or signal.take_profit is None
        ):
            return self._reject(
                signal,
                "Candidate signal missing entry, stop_loss, or take_profit",
                failed_check="signal_levels_present",
            )
        passed.append("signal_levels_present")

        if self.state.emergency_stop_active:
            return self._reject(
                signal,
                f"Emergency stop active: {self.state.emergency_stop_reason or 'manual'}",
                event_type=RiskEventType.EMERGENCY_STOP,
                checks_passed=passed,
                failed_check="emergency_stop",
            )
        passed.append("emergency_stop_clear")

        if not self._settings.trading_enabled:
            return self._reject(
                signal,
                "TRADING_ENABLED is false",
                checks_passed=passed,
                failed_check="trading_enabled",
            )
        passed.append("trading_enabled")

        if self._settings.trading_mode.lower() != "demo":
            return self._reject(
                signal,
                f"Non-demo TRADING_MODE '{self._settings.trading_mode}' blocked",
                checks_passed=passed,
                failed_check="demo_mode_config",
            )
        passed.append("demo_mode_config")

        try:
            terminal = self._mt5.get_terminal_info()
            account = self._mt5.get_account_info()
            symbol_info = self._mt5.get_symbol_info(signal.symbol)
            tick = self._mt5.get_market_tick(signal.symbol)
            positions = self._mt5.get_positions()
        except MT5Error as exc:
            return self._reject(
                signal,
                f"Fail-closed: unable to verify MT5 state ({exc})",
                checks_passed=passed,
                failed_check="mt5_state_available",
            )
        passed.append("mt5_state_available")

        if not (terminal.connected and terminal.trade_allowed):
            return self._reject(
                signal,
                "Terminal disconnected or trading disabled",
                checks_passed=passed,
                failed_check="terminal_permissions",
                account_equity=account.equity,
            )
        if account.trade_mode != TradeMode.DEMO:
            return self._reject(
                signal,
                f"Non-demo account mode '{account.trade_mode.value}' rejected",
                checks_passed=passed,
                failed_check="account_demo_mode",
                account_equity=account.equity,
            )
        if not (account.trade_allowed and account.trade_expert):
            return self._reject(
                signal,
                "Account trading or expert permissions disabled",
                checks_passed=passed,
                failed_check="account_permissions",
                account_equity=account.equity,
            )
        if not symbol_info.trade_allowed:
            return self._reject(
                signal,
                f"Symbol '{signal.symbol}' is not tradable",
                checks_passed=passed,
                failed_check="symbol_tradable",
                account_equity=account.equity,
            )
        passed.extend(["terminal_permissions", "account_demo_mode", "symbol_tradable"])

        try:
            validate_tick(tick, max_age_seconds=self._limits.max_tick_age_seconds)
        except DataQualityError as exc:
            return self._reject(
                signal,
                f"Tick data quality failed: {exc}",
                checks_passed=passed,
                failed_check="tick_freshness",
                account_equity=account.equity,
                spread_points=tick.spread_points,
            )
        if tick.spread_points > self._limits.max_spread_points:
            return self._reject(
                signal,
                f"Spread {tick.spread_points} exceeds max {self._limits.max_spread_points}",
                checks_passed=passed,
                failed_check="max_spread",
                account_equity=account.equity,
                spread_points=tick.spread_points,
            )
        passed.extend(["tick_freshness", "max_spread"])

        daily_loss_pct, drawdown_pct = self._update_equity_watermarks(
            account.equity,
            datetime.now(UTC),
        )
        if daily_loss_pct >= self._limits.max_daily_loss:
            return self._reject(
                signal,
                f"Daily loss {daily_loss_pct:.4f} reached limit {self._limits.max_daily_loss:.4f}",
                event_type=RiskEventType.CIRCUIT_BREAKER,
                checks_passed=passed,
                failed_check="max_daily_loss",
                account_equity=account.equity,
                daily_loss_pct=daily_loss_pct,
                drawdown_pct=drawdown_pct,
                spread_points=tick.spread_points,
            )
        if drawdown_pct >= self._limits.max_drawdown:
            return self._reject(
                signal,
                f"Drawdown {drawdown_pct:.4f} reached limit {self._limits.max_drawdown:.4f}",
                event_type=RiskEventType.CIRCUIT_BREAKER,
                checks_passed=passed,
                failed_check="max_drawdown",
                account_equity=account.equity,
                daily_loss_pct=daily_loss_pct,
                drawdown_pct=drawdown_pct,
                spread_points=tick.spread_points,
            )
        passed.extend(["max_daily_loss", "max_drawdown"])

        if len(positions) >= self._limits.max_open_positions:
            return self._reject(
                signal,
                f"Open positions {len(positions)} >= max {self._limits.max_open_positions}",
                checks_passed=passed,
                failed_check="max_open_positions",
                account_equity=account.equity,
                daily_loss_pct=daily_loss_pct,
                drawdown_pct=drawdown_pct,
            )
        symbol_positions = [p for p in positions if p.symbol == signal.symbol]
        if len(symbol_positions) >= self._limits.max_positions_per_symbol:
            return self._reject(
                signal,
                f"Duplicate position exists for {signal.symbol}",
                checks_passed=passed,
                failed_check="max_positions_per_symbol",
                account_equity=account.equity,
                daily_loss_pct=daily_loss_pct,
                drawdown_pct=drawdown_pct,
            )
        passed.extend(["max_open_positions", "max_positions_per_symbol"])

        if signal.direction == SignalDirection.BUY and not (
            signal.stop_loss < signal.entry_price < signal.take_profit
        ):
            return self._reject(
                signal,
                "Invalid BUY SL/TP geometry",
                checks_passed=passed,
                failed_check="sl_tp_geometry",
                account_equity=account.equity,
            )
        if signal.direction == SignalDirection.SELL and not (
            signal.take_profit < signal.entry_price < signal.stop_loss
        ):
            return self._reject(
                signal,
                "Invalid SELL SL/TP geometry",
                checks_passed=passed,
                failed_check="sl_tp_geometry",
                account_equity=account.equity,
            )
        passed.append("sl_tp_geometry")

        if account.margin_free <= 0:
            return self._reject(
                signal,
                "Insufficient free margin",
                checks_passed=passed,
                failed_check="free_margin",
                account_equity=account.equity,
            )
        passed.append("free_margin")

        try:
            volume = calculate_position_size(
                account,
                symbol_info,
                entry_price=signal.entry_price,
                stop_loss=signal.stop_loss,
                risk_fraction=self._limits.max_risk_per_trade,
            )
        except ExecutionValidationError as exc:
            return self._reject(
                signal,
                f"Position sizing failed: {exc}",
                checks_passed=passed,
                failed_check="position_sizing",
                account_equity=account.equity,
            )
        passed.append("position_sizing")

        self._repo.record_event(
            symbol=signal.symbol,
            event_type=RiskEventType.APPROVED,
            reason="All independent risk checks passed",
            decision_id=signal.decision_id,
            account_equity=account.equity,
            daily_loss_pct=daily_loss_pct,
            drawdown_pct=drawdown_pct,
            spread_points=tick.spread_points,
            details={"calculated_volume": volume, "checks_passed": passed},
        )
        logger.info(
            "risk_check_approved",
            extra={
                "decision_id": signal.decision_id,
                "symbol": signal.symbol,
                "volume": volume,
            },
        )
        return RiskEvaluationResult(
            approved=True,
            event_type=RiskEventType.APPROVED,
            reason="All independent risk checks passed",
            calculated_volume=volume,
            checks_passed=passed,
        )
