from fastapi.testclient import TestClient

from app.api.health import get_db_health_checker
from app.main import create_app


def test_health_endpoint_returns_200_when_database_healthy() -> None:
    application = create_app()
    application.dependency_overrides[get_db_health_checker] = lambda: (lambda: True)

    with TestClient(application) as client:
        response = client.get("/health")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "healthy"
    assert body["application"] == "Adaptive Forex AI"
    assert body["trading_mode"] == "demo"
    assert body["trading_enabled"] is False
    assert body["dependencies"]["database"] == "healthy"


def test_health_endpoint_returns_503_when_database_unhealthy() -> None:
    application = create_app()
    application.dependency_overrides[get_db_health_checker] = lambda: (lambda: False)

    with TestClient(application) as client:
        response = client.get("/health")

    assert response.status_code == 503
    body = response.json()
    assert body["status"] == "degraded"
    assert body["dependencies"]["database"] == "unhealthy"
