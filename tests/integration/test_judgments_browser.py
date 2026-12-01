# mypy: disable-error-code="index"
"""The judgment browser and the usage statistics, on the test database."""

import pytest
from fastapi.testclient import TestClient

pytestmark = pytest.mark.integration
QUESTION = "متى تعد الخصومة حضورية أمام المحكمة التجارية؟"


def test_judgments_list_pages_and_reports_a_total(client: TestClient) -> None:
    page = client.get("/api/judgments?limit=5").json()

    if page["total"] == 0:
        pytest.skip("no judgments in the test database (knowledge base folder absent)")
    assert len(page["items"]) == min(5, page["total"])
    assert {"case_number", "year_ah", "outcome", "snippet"} <= set(page["items"][0])


def test_a_filter_keeps_only_matching_judgments(client: TestClient) -> None:
    facets = client.get("/api/judgments/facets").json()
    if not facets["outcomes"]:
        pytest.skip("no judgments in the test database")
    outcome = facets["outcomes"][0]

    page = client.get(f"/api/judgments?outcome={outcome['value']}&limit=100").json()

    assert page["total"] == outcome["count"]
    assert all(item["outcome"] == outcome["value"] for item in page["items"])


def test_a_word_search_finds_judgments_that_contain_it(client: TestClient) -> None:
    page = client.get("/api/judgments", params={"q": "المحكمة"}).json()
    if page["total"] == 0:
        pytest.skip("no judgments in the test database")

    judgment = client.get(f"/api/judgments/{page['items'][0]['id']}").json()

    assert judgment["sections"] and judgment["sections"][0]["section"] in (
        "summary",
        "facts",
        "reasons",
        "ruling",
    )
    assert client.get("/api/judgments", params={"q": "كلمةغيرموجودةابدا"}).json()["total"] == 0
    assert client.get("/api/judgments/999999999").status_code == 404


def test_stats_count_the_runs_and_their_tool_calls(client: TestClient) -> None:
    before = client.get("/api/stats").json()
    run = client.post("/api/runs", json={"use_case": "UC-1", "input": {"question": QUESTION}})
    calls = len(run.json()["trace"])

    after = client.get("/api/stats").json()

    assert after["runs"] == before["runs"] + 1
    assert after["by_use_case"]["UC-1"] == before["by_use_case"].get("UC-1", 0) + 1
    assert (
        sum(t["calls"] for t in after["tools"]) == sum(t["calls"] for t in before["tools"]) + calls
    )
    assert after["gate"]["claims_checked"] >= after["gate"]["claims_passed"]
