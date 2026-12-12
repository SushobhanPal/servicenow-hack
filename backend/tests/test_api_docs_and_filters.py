from fastapi.testclient import TestClient

from tests.conftest import login_and_get_headers


def test_swagger_docs_and_openapi_available(client: TestClient) -> None:
    docs_resp = client.get("/docs")
    assert docs_resp.status_code == 200
    assert "Swagger UI" in docs_resp.text

    schema_resp = client.get("/openapi.json")
    assert schema_resp.status_code == 200
    paths = schema_resp.json()["paths"]
    assert "/api/v1/auth/login" in paths
    assert "/api/v1/chat/sessions" in paths
    assert "/api/v1/triage/analyze" in paths
    assert "/api/v1/departments/me/cases" in paths
    assert "/api/v1/admin/departments" in paths


def test_department_dashboard_filters_and_catalog(client: TestClient) -> None:
    s1_headers = login_and_get_headers(client, "STU-1001")
    fa_headers = login_and_get_headers(client, "STAFF-FA-01")
    mh_headers = login_and_get_headers(client, "STAFF-MH-01")

    # Department catalog returns all 10 seeded departments
    depts = client.get("/api/v1/departments", headers=s1_headers)
    assert depts.status_code == 200
    codes = {d["code"] for d in depts.json()}
    assert codes == {
        "ACADEMIC_WELFARE",
        "MENTAL_HEALTH",
        "FINANCIAL_AID",
        "GRIEVANCE_REDRESSAL",
        "HEALTH_MEDICAL",
        "HOSTEL_ACCOMMODATION",
        "CAREER_PLACEMENT",
        "WOMEN_GENDER_WELFARE",
        "SPORTS_CULTURE",
        "INCLUSIVITY_SAFETY",
    }

    # Create a Financial Aid case
    session_id = client.post("/api/v1/chat/sessions", json={}, headers=s1_headers).json()["id"]
    client.post(
        f"/api/v1/chat/sessions/{session_id}/messages",
        json={"content": "I urgently need help with tuition fees because of eviction risk."},
        headers=s1_headers,
    )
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

    # Financial Aid dashboard finds it when filtering urgency=HIGH
    fa_cases = client.get(
        "/api/v1/departments/FINANCIAL_AID/cases?urgency=HIGH",
        headers=fa_headers,
    )
    assert fa_cases.status_code == 200
    assert any(c["case_reference"] == case_ref for c in fa_cases.json())

    # Mental Health staff cannot query FINANCIAL_AID dashboard
    forbidden = client.get(
        "/api/v1/departments/FINANCIAL_AID/cases",
        headers=mh_headers,
    )
    assert forbidden.status_code == 403
