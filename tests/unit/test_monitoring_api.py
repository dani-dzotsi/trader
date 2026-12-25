from datetime import UTC, datetime

from fastapi.testclient import TestClient

from app.api.deps import (
    get_learning_repo,
    get_ml_repo,
    get_mt5_client,
    get_risk_repo,
    get_risk_state,
    get_strategy_repo,
)
from app.core.config import Settings, get_settings
from app.main import create_app
from app.mt5.mock_client import MT5MockClient
from app.risk.engine import RiskState
from app.risk.models import RiskEventRecord


def _make_settings(**overrides: object) -> Settings:
    defaults: dict[str, object] = {
        "database_url": "postgresql+psycopg://u:p@localhost:5435/db",
        "mt5_login": 12345678,
        "mt5_password": "secret",
        "mt5_server": "Exness-MT5Trial",
        "trading_mode": "demo",
        "trading_enabled": False,
        "admin_api_key": "test-admin-secret",
    }
    defaults.update(overrides)
    return Settings(_env_file=None, **defaults)  # type: ignore[arg-type]


class _FakeLearningRepo:
    def list_outcomes(self, **_kw: object) -> list[object]:
        return []


class _FakeStrategyRepo:
    def list_decisions(self, *_args: object, **_kw: object) -> list[object]:
        return []


class _FakeMLRepo:
    def list_models(self, *_args: object, **_kw: object) -> list[object]:
        return []


class _FakeRiskRepo:
    def __init__(self) -> None:
        self.events: list[RiskEventRecord] = []

    def record_event(self, **kwargs: object) -> RiskEventRecord:
        ev = RiskEventRecord(
            id=len(self.events) + 1,
            decision_id=None,
            symbol=str(kwargs["symbol"]),
            event_type=kwargs["event_type"].value,  # type: ignore[attr-defined]
            reason=str(kwargs["reason"]),
            details_json={},
            created_at=datetime.now(UTC),
        )
        self.events.append(ev)
        return ev

    def list_events(self, **_kw: object) -> list[RiskEventRecord]:
        return list(self.events)


def test_monitoring_endpoints_and_emergency_stop_auth() -> None:
    settings = _make_settings()
    client_mt5 = MT5MockClient(settings)
    risk_state = RiskState()
    risk_repo = _FakeRiskRepo()

    application = create_app()
    application.dependency_overrides[get_settings] = lambda: settings
    application.dependency_overrides[get_mt5_client] = lambda: client_mt5
    application.dependency_overrides[get_risk_state] = lambda: risk_state
    application.dependency_overrides[get_learning_repo] = lambda: _FakeLearningRepo()
    application.dependency_overrides[get_strategy_repo] = lambda: _FakeStrategyRepo()
    application.dependency_overrides[get_ml_repo] = lambda: _FakeMLRepo()
    application.dependency_overrides[get_risk_repo] = lambda: risk_repo

    with TestClient(application) as client:
        # Disconnected MT5 -> /api/status works, /api/account & /api/positions return 503
        st = client.get("/api/status")
        assert st.status_code == 200
        assert st.json()["mt5_connected"] is False

        assert client.get("/api/account").status_code == 503
        assert client.get("/api/positions").status_code == 503

        # Connected MT5 -> /api/account & /api/positions return 200
        client_mt5.connect()
        acc = client.get("/api/account")
        assert acc.status_code == 200
        assert acc.json()["login"] == 12345678
        assert client.get("/api/positions").status_code == 200

        # Read-only DB-backed endpoints
        assert client.get("/api/performance").status_code == 200
        assert client.get("/api/trades").status_code == 200
        assert client.get("/api/decisions").status_code == 200
        assert client.get("/api/models").status_code == 200
        assert client.get("/api/risk-events").status_code == 200

        # Emergency stop requires X-API-Key when admin_api_key is configured
        unauth = client.post("/api/emergency-stop", json={"reason": "halt"})
        assert unauth.status_code == 401

        auth = client.post(
            "/api/emergency-stop",
            json={"reason": "halt"},
            headers={"X-API-Key": "test-admin-secret"},
        )
        assert auth.status_code == 200
        assert auth.json()["emergency_stop_active"] is True
        assert risk_state.emergency_stop_active is True

        clear = client.post(
            "/api/emergency-stop/clear",
            headers={"X-API-Key": "test-admin-secret"},
        )
        assert clear.status_code == 200
        assert clear.json()["emergency_stop_active"] is False
