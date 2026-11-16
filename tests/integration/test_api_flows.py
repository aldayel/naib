# mypy: disable-error-code="index,union-attr,arg-type"
"""The public API end to end, with the scripted provider, on the test database."""

import io
import json

import pytest
from docx import Document
from fastapi.testclient import TestClient

from naib.ingest.pseudonymize import leak_scan

pytestmark = pytest.mark.integration
QUESTION = "متى تعد الخصومة حضورية أمام المحكمة التجارية؟"


def start(client: TestClient, use_case: str, payload: dict[str, str], mode: str = "agent") -> dict:  # type: ignore[type-arg]
    response = client.post("/api/runs", json={"use_case": use_case, "input": payload, "mode": mode})
    assert response.status_code in (200, 202), response.text
    return response.json()  # type: ignore[no-any-return]


def test_uc1_returns_a_verified_answer_with_a_full_trace(client: TestClient) -> None:
    view = start(client, "UC-1", {"question": QUESTION})

    assert view["status"] == "completed" and view["result"]["answer_type"] == "answer"
    assert [call["tool"] for call in view["trace"]] == ["search_law", "search_judgments"]
    assert all(call["result_sha256"] and call["latency_ms"] >= 0 for call in view["trace"])
    assert view["gate_report"]["final"]["citations_passed"] == len(
        [c for claim in view["result"]["claims"] for c in claim["citations"]]
    )
    assert view["meta"]["prompt_version"] == "v1" and view["meta"]["provider"] == "fake"
    assert view["result"]["disclaimer"] == "مُعدّ بمساعدة الذكاء الاصطناعي — يتطلب مراجعة المحامي"
    assert client.get(f"/api/runs/{view['id']}").json()["result"] == view["result"]


def test_citation_offsets_highlight_the_quote_in_the_source(client: TestClient) -> None:
    view = start(client, "UC-1", {"question": QUESTION})
    citation = view["result"]["claims"][0]["citations"][0]

    source = client.get(f"/api/runs/{view['id']}/sources/{citation['source']['source_id']}").json()

    span = source["text"][citation["start"] : citation["end"]]
    assert " ".join(span.split()) == " ".join(citation["quote"].split())


def test_a_source_the_run_did_not_retrieve_is_not_served(client: TestClient) -> None:
    view = start(client, "UC-1", {"question": QUESTION})

    assert client.get(f"/api/runs/{view['id']}/sources/L999999").status_code == 404
    assert client.get("/api/runs/does-not-exist").status_code == 404


def test_baseline_mode_runs_the_fixed_workflow(client: TestClient) -> None:
    view = start(client, "UC-1", {"question": QUESTION}, mode="baseline")

    assert view["mode"] == "baseline" and view["status"] == "completed"
    assert [(call["tool"], call["args"]["k"]) for call in view["trace"]] == [
        ("search_law", 8),
        ("search_judgments", 8),
    ]
    assert view["meta"]["llm_calls"] <= 2  # one answer, plus at most the single repair round


def test_ask_lawyer_pauses_with_202_and_answer_resumes_the_same_run(client: TestClient) -> None:
    response = client.post(
        "/api/runs",
        json={"use_case": "UC-2", "input": {"facts": "[اسأل] نزاع على ثمن بضاعة موردة"}},
    )
    paused = response.json()

    assert response.status_code == 202 and paused["status"] == "paused"
    assert paused["pending_question"]["options"] == ["نعم", "لا"] and paused["result"] is None
    assert client.post(f"/api/runs/{paused['id']}/answer", json={"answer": ""}).status_code == 422

    resumed = client.post(f"/api/runs/{paused['id']}/answer", json={"answer": "لا"}).json()

    assert resumed["id"] == paused["id"] and resumed["status"] == "completed"
    assert [call["tool"] for call in resumed["trace"]][-1] == "ask_lawyer"
    assert client.post(f"/api/runs/{paused['id']}/answer", json={"answer": "لا"}).status_code == 409


def test_memo_export_is_blocked_until_every_section_is_approved(client: TestClient) -> None:
    brief = start(client, "UC-2", {"facts": "تعاقدت مؤسسة على توريد بضاعة ولم يسدد المشتري الثمن"})
    memo = start(client, "UC-3", {"brief_run_id": brief["id"], "position": "المطالبة بثمن البضاعة"})
    run_id = memo["id"]

    assert memo["status"] == "awaiting_approval"
    for key in ("facts", "legal_basis", "precedents"):
        assert client.get(f"/api/runs/{run_id}/export").status_code == 409
        memo = client.post(
            f"/api/runs/{run_id}/approval", json={"section_key": key, "decision": "approved"}
        ).json()
    wrong = client.post(
        f"/api/runs/{run_id}/approval", json={"section_key": "facts", "decision": "approved"}
    )
    assert wrong.status_code == 409
    assert client.get(f"/api/runs/{run_id}/export").status_code == 409

    done = client.post(
        f"/api/runs/{run_id}/approval",
        json={"section_key": "requests", "decision": "edited", "edited_text": "نطلب الحكم بالثمن."},
    ).json()
    export = client.get(f"/api/runs/{run_id}/export")

    assert done["status"] == "completed"
    assert [a["decision"] for a in done["approvals"]] == [
        "approved",
        "approved",
        "approved",
        "edited",
    ]
    assert export.status_code == 200
    document = Document(io.BytesIO(export.content))
    disclaimer = "مُعدّ بمساعدة الذكاء الاصطناعي — يتطلب مراجعة المحامي"
    assert document.sections[0].footer.paragraphs[0].text == disclaimer  # repeated on every page
    assert any("نطلب الحكم بالثمن." in paragraph.text for paragraph in document.paragraphs)


def test_memo_needs_a_completed_brief(client: TestClient) -> None:
    response = client.post(
        "/api/runs",
        json={"use_case": "UC-3", "input": {"brief_run_id": "missing", "position": "موقف"}},
    )

    assert response.status_code == 422


@pytest.mark.parametrize(
    "body",
    [
        {"use_case": "UC-1", "input": {"question": ""}},
        {"use_case": "UC-1", "input": {"question": "   "}},
        {"use_case": "UC-1", "input": {}},
        {"use_case": "UC-1", "input": {"question": "س" * 20_001}},
        {"use_case": "UC-9", "input": {"question": "س"}},
        {"use_case": "UC-1", "input": {"question": "س"}, "mode": "turbo"},
        {"use_case": "UC-3", "input": {"facts": "س"}, "mode": "baseline"},
    ],
)
def test_bad_requests_are_rejected_with_422(client: TestClient, body: dict) -> None:  # type: ignore[type-arg]
    assert client.post("/api/runs", json=body).status_code == 422


@pytest.mark.parametrize(
    "question",
    [
        "س" * 20_000,
        "What is the limitation period for a cheque claim؟ وما مدة التقادم",
        "وش يصير لو ما سدد المشتري قيمة البضاعة اللي استلمها؟",
        "ما عقوبة السرقة في نظام مكافحة الجرائم المعلوماتية؟",
        "'; DROP TABLE runs; -- <script>alert(1)</script>",
    ],
)
def test_unusual_inputs_complete_without_error(client: TestClient, question: str) -> None:
    view = start(client, "UC-1", {"question": question})

    assert view["status"] == "completed"
    assert view["result"]["answer_type"] in ("answer", "not_found")
    assert client.get("/ready").status_code == 200


def test_api_responses_carry_no_direct_identifiers(client: TestClient) -> None:
    view = start(client, "UC-2", {"facts": "خلاف بين شريكين على أرباح مؤسسة تجارية"})

    assert leak_scan(json.dumps(view, ensure_ascii=False)) == []


def test_config_exposes_no_secret(client: TestClient) -> None:
    config = client.get("/config").json()

    assert set(config) == {
        "evaluation_mode",
        "provider",
        "model",
        "tool_call_budget",
        "auth_required",
    }
    assert "key" not in json.dumps(config).lower()
