from fastapi.testclient import TestClient

from app.api.deps import get_llm
from app.integrations.llm.base import BaseLLMProvider, LLMProviderUnavailableError
from app.schemas.triage import LLMAnalyzeInput
from tests.conftest import login_and_get_headers


def test_chat_session_lifecycle_and_ownership(client: TestClient) -> None:
    s1_headers = login_and_get_headers(client, "STU-1001")
    s2_headers = login_and_get_headers(client, "STU-1002")

    create_resp = client.post(
        "/api/v1/chat/sessions",
        json={"title": "Exam stress"},
        headers=s1_headers,
    )
    assert create_resp.status_code == 201
    session_id = create_resp.json()["id"]

    # Send message and receive mock LLM reply
    msg_resp = client.post(
        f"/api/v1/chat/sessions/{session_id}/messages",
        json={"content": "I am feeling very anxious about my upcoming exams."},
        headers=s1_headers,
    )
    assert msg_resp.status_code == 201
    exchange = msg_resp.json()
    assert exchange["student_message"]["sender_type"] == "STUDENT"
    assert exchange["assistant_message"]["sender_type"] == "ASSISTANT"
    assert exchange["llm_provider"] == "mock"
    assert exchange["is_fallback"] is False
    assert len(exchange["assistant_message"]["content"]) > 10

    # List messages
    hist_resp = client.get(f"/api/v1/chat/sessions/{session_id}/messages", headers=s1_headers)
    assert hist_resp.status_code == 200
    assert len(hist_resp.json()) == 2

    # Another student cannot access or post to Student 1's session
    assert client.get(f"/api/v1/chat/sessions/{session_id}", headers=s2_headers).status_code == 403
    assert (
        client.get(f"/api/v1/chat/sessions/{session_id}/messages", headers=s2_headers).status_code
        == 403
    )
    assert (
        client.post(
            f"/api/v1/chat/sessions/{session_id}/messages",
            json={"content": "Snooping"},
            headers=s2_headers,
        ).status_code
        == 403
    )
    # Another student cannot delete Student 1's session
    assert client.delete(f"/api/v1/chat/sessions/{session_id}", headers=s2_headers).status_code == 403

    # Submitting a case and then deleting the chat preserves the submitted SupportCase
    triage = client.post(
        "/api/v1/triage/analyze",
        json={"session_id": session_id},
        headers=s1_headers,
    ).json()
    case_ref = client.post(
        f"/api/v1/chat/sessions/{session_id}/support-cases",
        json={"confirm_submission": True, "triage_assessment_id": triage["id"]},
        headers=s1_headers,
    ).json()["case_reference"]

    del_resp = client.delete(f"/api/v1/chat/sessions/{session_id}", headers=s1_headers)
    assert del_resp.status_code == 200
    assert client.get(f"/api/v1/chat/sessions/{session_id}", headers=s1_headers).status_code == 404
    assert client.get(f"/api/v1/student/cases/{case_ref}", headers=s1_headers).status_code == 200


def test_triage_analysis_recommendations_and_concern_update(client: TestClient) -> None:
    s1_headers = login_and_get_headers(client, "STU-1001")
    session_id = client.post("/api/v1/chat/sessions", json={}, headers=s1_headers).json()["id"]

    # Initial message about tuition fees
    client.post(
        f"/api/v1/chat/sessions/{session_id}/messages",
        json={"content": "I am struggling to pay my tuition fee this semester."},
        headers=s1_headers,
    )

    triage_1 = client.post(
        "/api/v1/triage/analyze",
        json={"session_id": session_id},
        headers=s1_headers,
    )
    assert triage_1.status_code == 200
    t1_data = triage_1.json()
    assert t1_data["concern_category"] == "FINANCIAL_AID"
    assert t1_data["suggested_department_code"] == "FINANCIAL_AID"
    assert len(t1_data["recommendations"]) >= 1
    assert t1_data["recommendations"][0]["eligibility_info"]
    assert t1_data["recommendations"][0]["estimated_waiting_time"]

    # Fetch recommendations endpoint
    rec_resp = client.get(
        f"/api/v1/triage/{t1_data['id']}/recommendations",
        headers=s1_headers,
    )
    assert rec_resp.status_code == 200
    assert rec_resp.json()[0]["department_code"] == "FINANCIAL_AID"

    # Student updates concern in the SAME session (urgent mental health + academic)
    triage_2 = client.post(
        "/api/v1/triage/analyze",
        json={
            "session_id": session_id,
            "concern_text": (
                "Actually it is urgent: I am having severe panic attacks and anxiety "
                "and failing my exam tomorrow."
            ),
        },
        headers=s1_headers,
    )
    assert triage_2.status_code == 200
    t2_data = triage_2.json()
    assert t2_data["id"] != t1_data["id"]
    assert t2_data["concern_category"] == "MENTAL_HEALTH"
    assert t2_data["urgency"] == "HIGH"
    assert t2_data["requires_human_review"] is True
    dept_codes = {r["department_code"] for r in t2_data["recommendations"]}
    assert "MENTAL_HEALTH" in dept_codes
    assert "ACADEMIC_WELFARE" in dept_codes


def test_llm_unavailable_returns_safe_fallback(client: TestClient) -> None:
    class BrokenLLMProvider(BaseLLMProvider):
        provider_name = "http_external"
        is_mock = False

        def analyze_concern(self, payload: LLMAnalyzeInput):
            raise LLMProviderUnavailableError("Upstream timeout")

    client.app.dependency_overrides[get_llm] = lambda: BrokenLLMProvider()  # type: ignore[attr-defined]
    try:
        s1_headers = login_and_get_headers(client, "STU-1001")
        session_id = client.post("/api/v1/chat/sessions", json={}, headers=s1_headers).json()["id"]
        client.post(
            f"/api/v1/chat/sessions/{session_id}/messages",
            json={"content": "I need help with my situation."},
            headers=s1_headers,
        )
        triage_resp = client.post(
            "/api/v1/triage/analyze",
            json={"session_id": session_id},
            headers=s1_headers,
        )
        assert triage_resp.status_code == 200
        data = triage_resp.json()
        assert data["is_fallback"] is True
        assert data["requires_human_review"] is True
        assert data["suggested_department_code"] == "INCLUSIVITY_SAFETY"
    finally:
        client.app.dependency_overrides.pop(get_llm, None)  # type: ignore[attr-defined]
