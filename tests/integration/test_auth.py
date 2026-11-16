# mypy: disable-error-code="index,union-attr,arg-type"
"""Access control: open without codes; with codes, a bearer code decides the role."""

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from naib.api.events import bus
from naib.api.main import app
from naib.ingest.judgments import JudgmentIngestStats
from naib.settings import Settings, get_settings

pytestmark = pytest.mark.integration
QUESTION = "متى تعد الخصومة حضورية أمام المحكمة التجارية؟"
LAWYER = {"Authorization": "Bearer lawyer-test-code"}
STUDENT = {"Authorization": "Bearer student-test-code"}
UC1 = {"use_case": "UC-1", "input": {"question": QUESTION}}


@pytest.fixture
def secured(test_settings: Settings, ingest_stats: JudgmentIngestStats) -> Iterator[TestClient]:
    """The same app as ``client``, with both access codes configured."""
    settings = test_settings.model_copy(
        update={
            "lawyer_access_code": SecretStr("lawyer-test-code"),
            "student_access_code": SecretStr("student-test-code"),
        }
    )
    app.dependency_overrides[get_settings] = lambda: settings
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def memo_run(client: TestClient) -> str:
    """A UC-3 run waiting for the first approval, created by the lawyer."""
    facts = {"facts": "تعاقدت مؤسسة على توريد بضاعة ولم يسدد المشتري الثمن"}
    brief = client.post("/api/runs", json={"use_case": "UC-2", "input": facts}, headers=LAWYER)
    memo = client.post(
        "/api/runs",
        json={
            "use_case": "UC-3",
            "input": {"brief_run_id": brief.json()["id"], "position": "المطالبة بثمن البضاعة"},
        },
        headers=LAWYER,
    )
    assert memo.status_code == 202, memo.text
    return str(memo.json()["id"])


def test_without_codes_the_api_is_open_and_the_caller_is_a_lawyer(client: TestClient) -> None:
    assert client.get("/config").json()["auth_required"] is False
    assert client.get("/api/session").json() == {"role": "lawyer"}
    assert client.post("/api/runs", json=UC1).status_code == 200


def test_with_codes_a_missing_or_wrong_code_gets_401(secured: TestClient) -> None:
    assert secured.get("/config").json()["auth_required"] is True
    for headers in (
        {},
        {"Authorization": "Bearer wrong"},
        {"Authorization": "Bearer "},
        {"Authorization": "Basic lawyer-test-code"},
        {"Authorization": "Bearer رمز-غير-صحيح".encode()},
    ):
        assert secured.get("/api/session", headers=headers).status_code == 401
        assert secured.post("/api/runs", json=UC1, headers=headers).status_code == 401
        assert secured.get("/api/runs/any", headers=headers).status_code == 401
        assert secured.get("/api/runs/any/export", headers=headers).status_code == 401
    # The query parameter is for the events route only.
    assert secured.get("/api/session?access=lawyer-test-code").status_code == 401
    assert secured.get("/api/runs/any/events").status_code == 401
    assert secured.get("/api/runs/any/events?access=wrong").status_code == 401


def test_health_ready_and_config_stay_open(secured: TestClient) -> None:
    assert secured.get("/health").status_code == 200
    assert secured.get("/ready").status_code == 200
    assert "code" not in secured.get("/config").text.lower()


def test_one_configured_code_is_enough_to_close_the_api(
    test_settings: Settings, ingest_stats: JudgmentIngestStats
) -> None:
    settings = test_settings.model_copy(
        update={"lawyer_access_code": SecretStr(""), "student_access_code": SecretStr("s-code")}
    )
    app.dependency_overrides[get_settings] = lambda: settings
    try:
        with TestClient(app) as only_student:
            assert only_student.get("/api/session").status_code == 401
            ok = only_student.get("/api/session", headers={"Authorization": "Bearer s-code"})
            assert ok.json() == {"role": "student"}
    finally:
        app.dependency_overrides.clear()


def test_lawyer_code_has_full_access(secured: TestClient) -> None:
    assert secured.get("/api/session", headers=LAWYER).json() == {"role": "lawyer"}
    run_id = memo_run(secured)

    approval = secured.post(
        f"/api/runs/{run_id}/approval",
        json={"section_key": "facts", "decision": "approved"},
        headers=LAWYER,
    )
    export = secured.get(f"/api/runs/{run_id}/export", headers=LAWYER)

    assert approval.status_code == 202
    assert export.status_code == 409  # allowed for the role; blocked only by the approvals


def test_student_may_research_but_not_draft_approve_or_export(secured: TestClient) -> None:
    assert secured.get("/api/session", headers=STUDENT).json() == {"role": "student"}
    run_id = memo_run(secured)

    research = secured.post("/api/runs", json=UC1, headers=STUDENT)
    memo = secured.post(
        "/api/runs",
        json={"use_case": "UC-3", "input": {"brief_run_id": "x", "position": "موقف"}},
        headers=STUDENT,
    )
    approval = secured.post(
        f"/api/runs/{run_id}/approval",
        json={"section_key": "facts", "decision": "approved"},
        headers=STUDENT,
    )
    export = secured.get(f"/api/runs/{run_id}/export", headers=STUDENT)

    assert research.status_code == 200 and research.json()["status"] == "completed"
    assert secured.get(f"/api/runs/{research.json()['id']}", headers=STUDENT).status_code == 200
    assert [memo.status_code, approval.status_code, export.status_code] == [403, 403, 403]
    assert "lawyer role only" in memo.json()["detail"] and "للمحامي" in memo.json()["detail"]
    still_waiting = secured.get(f"/api/runs/{run_id}", headers=LAWYER).json()
    assert still_waiting["status"] == "awaiting_approval" and still_waiting["approvals"] == []


def test_student_may_answer_an_ask_lawyer_question(secured: TestClient) -> None:
    paused = secured.post(
        "/api/runs",
        json={"use_case": "UC-2", "input": {"facts": "[اسأل] نزاع على ثمن بضاعة موردة"}},
        headers=STUDENT,
    )
    assert paused.status_code == 202 and paused.json()["status"] == "paused"

    resumed = secured.post(
        f"/api/runs/{paused.json()['id']}/answer", json={"answer": "لا"}, headers=STUDENT
    )

    assert resumed.status_code == 200 and resumed.json()["status"] == "completed"


def test_events_accept_the_code_as_a_query_parameter(secured: TestClient) -> None:
    bus.publish("auth-test-run", {"type": "completed", "run_id": "auth-test-run"})

    by_query = secured.get("/api/runs/auth-test-run/events?access=student-test-code")
    by_header = secured.get("/api/runs/auth-test-run/events", headers=LAWYER)

    assert by_query.status_code == 200 and '"completed"' in by_query.text
    assert by_header.status_code == 200
