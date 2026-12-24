from datetime import UTC, datetime, timedelta

from app.core.config import Settings
from app.features.regime import MarketRegime
from app.mt5.mock_client import MT5MockClient
from app.mt5.schemas import AccountInfo, PositionInfo, TickData, Timeframe, TradeMode
from app.risk.engine import RiskEngine, RiskState
from app.risk.models import RiskEventRecord
from app.risk.repository import RiskRepository
from app.risk.schemas import RiskEventType, RiskLimitsConfig
from app.strategies.base import SignalDirection, StrategySignal


def _make_settings(**overrides: object) -> Settings:
    defaults: dict[str, object] = {
        "database_url": "postgresql+psycopg://u:p@localhost:5435/db",
        "mt5_login": 12345678,
        "mt5_password": "secret",
        "mt5_server": "Exness-MT5Trial",
        "trading_mode": "demo",
        "trading_enabled": True,
    }
    defaults.update(overrides)
    return Settings(_env_file=None, **defaults)  # type: ignore[arg-type]


class _InMemoryRiskRepo(RiskRepository):
    def __init__(self) -> None:
        self.events: list[RiskEventRecord] = []

    def record_event(self, **kwargs: object) -> RiskEventRecord:
        record = RiskEventRecord(
            id=len(self.events) + 1,
            decision_id=kwargs.get("decision_id"),  # type: ignore[arg-type]
            symbol=str(kwargs["symbol"]),
            event_type=kwargs["event_type"].value,  # type: ignore[attr-defined]
            reason=str(kwargs["reason"]),
            account_equity=kwargs.get("account_equity"),  # type: ignore[arg-type]
            daily_loss_pct=kwargs.get("daily_loss_pct"),  # type: ignore[arg-type]
            drawdown_pct=kwargs.get("drawdown_pct"),  # type: ignore[arg-type]
            spread_points=kwargs.get("spread_points"),  # type: ignore[arg-type]
            details_json=kwargs.get("details") or {},  # type: ignore[arg-type]
            created_at=datetime.now(UTC),
        )
        self.events.append(record)
        return record


def _buy_signal() -> StrategySignal:
    return StrategySignal(
        decision_id="dec-1",
        symbol="EURUSD",
        timeframe=Timeframe.H1,
        timestamp_utc=datetime(2026, 12, 24, 14, 0, tzinfo=UTC),
        strategy_name="trend_following_h4_h1",
        strategy_version="v1.0",
        direction=SignalDirection.BUY,
        entry_price=1.08500,
        stop_loss=1.08200,
        take_profit=1.09100,
        h4_regime=MarketRegime.TRENDING_UP,
        reason="Test signal",
        feature_snapshot={"atr_14": 0.0020},
    )


def test_risk_engine_approves_valid_candidate() -> None:
    settings = _make_settings()
    client = MT5MockClient(settings)
    client.connect()
    repo = _InMemoryRiskRepo()
    engine = RiskEngine(settings, RiskLimitsConfig(), client, repo)

    res = engine.evaluate_candidate(_buy_signal())
    assert res.approved is True
    assert res.event_type == RiskEventType.APPROVED
    assert res.calculated_volume == 0.16
    assert repo.events[-1].event_type == RiskEventType.APPROVED.value


def test_risk_engine_emergency_stop_and_clear() -> None:
    settings = _make_settings()
    client = MT5MockClient(settings)
    client.connect()
    repo = _InMemoryRiskRepo()
    engine = RiskEngine(settings, RiskLimitsConfig(), client, repo)

    engine.trigger_emergency_stop("Manual halt")
    res = engine.evaluate_candidate(_buy_signal())
    assert res.approved is False
    assert res.event_type == RiskEventType.EMERGENCY_STOP

    engine.clear_emergency_stop()
    res_after = engine.evaluate_candidate(_buy_signal())
    assert res_after.approved is True


def test_risk_engine_daily_loss_and_drawdown_circuit_breakers() -> None:
    settings = _make_settings()
    low_equity_account = AccountInfo(
        login=12345678,
        server="Exness-MT5Trial",
        trade_mode=TradeMode.DEMO,
        balance=9700.0,
        equity=9700.0,
        margin=0.0,
        margin_free=9700.0,
        currency="USD",
        leverage=200,
        trade_allowed=True,
        trade_expert=True,
    )
    client = MT5MockClient(settings, account_info=low_equity_account)
    client.connect()
    repo = _InMemoryRiskRepo()

    # 3% daily loss >= 2% limit
    state = RiskState(
        daily_start_equity=10000.0,
        peak_equity=10000.0,
        trading_day=datetime.now(UTC).date(),
    )
    engine = RiskEngine(settings, RiskLimitsConfig(), client, repo, state=state)
    res = engine.evaluate_candidate(_buy_signal())
    assert res.approved is False
    assert res.event_type == RiskEventType.CIRCUIT_BREAKER
    assert "max_daily_loss" in res.checks_failed


def test_risk_engine_rejects_duplicate_position_and_wide_spread() -> None:
    settings = _make_settings()
    existing = PositionInfo(
        ticket=1,
        symbol="EURUSD",
        volume=0.1,
        type="BUY",
        price_open=1.084,
        profit=0.0,
    )
    client_dup = MT5MockClient(settings, positions=[existing])
    client_dup.connect()
    engine_dup = RiskEngine(settings, RiskLimitsConfig(), client_dup, _InMemoryRiskRepo())
    res_dup = engine_dup.evaluate_candidate(_buy_signal())
    assert res_dup.approved is False
    assert "max_open_positions" in res_dup.checks_failed

    wide_tick = TickData(
        symbol="EURUSD",
        bid=1.08500,
        ask=1.08550,
        spread_points=50,
        timestamp_utc=datetime.now(UTC),
    )
    client_spread = MT5MockClient(settings, ticks={"EURUSD": wide_tick})
    client_spread.connect()
    engine_spread = RiskEngine(settings, RiskLimitsConfig(), client_spread, _InMemoryRiskRepo())
    res_spread = engine_spread.evaluate_candidate(_buy_signal())
    assert res_spread.approved is False
    assert "max_spread" in res_spread.checks_failed


def test_risk_engine_fails_closed_when_mt5_disconnected() -> None:
    settings = _make_settings()
    client = MT5MockClient(settings)  # Not connected
    engine = RiskEngine(settings, RiskLimitsConfig(), client, _InMemoryRiskRepo())

    res = engine.evaluate_candidate(_buy_signal())
    assert res.approved is False
    assert "mt5_state_available" in res.checks_failed

    stale_tick = TickData(
        symbol="EURUSD",
        bid=1.08500,
        ask=1.08512,
        spread_points=12,
        timestamp_utc=datetime.now(UTC) - timedelta(minutes=10),
    )
    client_stale = MT5MockClient(settings, ticks={"EURUSD": stale_tick})
    client_stale.connect()
    engine_stale = RiskEngine(settings, RiskLimitsConfig(), client_stale, _InMemoryRiskRepo())
    res_stale = engine_stale.evaluate_candidate(_buy_signal())
    assert res_stale.approved is False
    assert "tick_freshness" in res_stale.checks_failed
