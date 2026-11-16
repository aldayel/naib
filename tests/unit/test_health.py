from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from naib.api.main import app
from naib.settings import Settings, get_settings


@pytest.fixture
def client() -> Iterator[TestClient]:
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


@pytest.mark.unit
def test_health_returns_ok_without_database(client: TestClient) -> None:
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


@pytest.mark.unit
def test_ready_returns_200_when_database_answers(client: TestClient) -> None:
    app.dependency_overrides[get_settings] = lambda: Settings(db_url="sqlite://")

    response = client.get("/ready")

    assert response.status_code == 200
    assert response.json() == {"status": "ready", "database": "reachable"}


@pytest.mark.unit
def test_ready_returns_503_when_database_is_unreachable(client: TestClient) -> None:
    app.dependency_overrides[get_settings] = lambda: Settings(
        db_url="postgresql+psycopg://naib:naib@127.0.0.1:1/naib",
        db_connect_timeout_seconds=1,
    )

    response = client.get("/ready")

    assert response.status_code == 503
    assert response.json() == {"status": "not-ready", "database": "unreachable"}
