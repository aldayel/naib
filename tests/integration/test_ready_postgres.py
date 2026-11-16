import pytest
from fastapi.testclient import TestClient

from naib.api.main import app


@pytest.mark.integration
def test_ready_returns_200_against_the_compose_database() -> None:
    with TestClient(app) as client:
        response = client.get("/ready")

    assert response.status_code == 200, response.text
    assert response.json() == {"status": "ready", "database": "reachable"}
