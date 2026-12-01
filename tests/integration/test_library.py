# mypy: disable-error-code="index"
"""The read-only browsing routes: run history, corpus counts and the law library."""

import pytest
from fastapi.testclient import TestClient

from naib.api.routes.library import TITLE_CHARS, run_title

pytestmark = pytest.mark.integration
QUESTION = "متى تعد الخصومة حضورية أمام المحكمة التجارية؟"
LAW = "نظام المحاكم التجارية"


def test_run_history_lists_a_new_run_first_without_its_answer(client: TestClient) -> None:
    started = client.post(
        "/api/runs", json={"use_case": "UC-1", "input": {"question": QUESTION}}
    ).json()

    rows = client.get("/api/runs?limit=5").json()

    assert rows[0]["id"] == started["id"]
    assert rows[0]["title"] == QUESTION and rows[0]["status"] == "completed"
    assert rows[0]["tool_calls"] == len(started["trace"])
    assert "result" not in rows[0] and "trace" not in rows[0]


def test_run_history_filters_by_use_case(client: TestClient) -> None:
    client.post("/api/runs", json={"use_case": "UC-1", "input": {"question": QUESTION}})

    assert all(row["use_case"] == "UC-2" for row in client.get("/api/runs?use_case=UC-2").json())
    assert client.get("/api/runs?use_case=UC-9").status_code == 422


def test_corpus_counts_match_the_fixture_laws(client: TestClient) -> None:
    stats = client.get("/api/corpus").json()
    laws = client.get("/api/laws").json()

    assert stats["laws"] == len(laws) and stats["articles"] == sum(law["articles"] for law in laws)
    assert stats["judgments"] >= 0


def test_a_law_is_served_in_article_order(client: TestClient) -> None:
    law = client.get("/api/laws/articles", params={"name": LAW}).json()
    numbers = [a["number"] for a in law["articles"] if a["number"] is not None]

    assert law["name"] == LAW and law["articles"]
    assert numbers == sorted(numbers)
    assert client.get("/api/laws/articles", params={"name": "نظام غير موجود"}).status_code == 404


def test_run_title_is_shortened_and_on_one_line() -> None:
    assert run_title({"question": "سطر\nثان"}) == "سطر ثان"
    assert len(run_title({"facts": "ا" * 500})) == TITLE_CHARS + 1
    assert run_title({}) == ""
