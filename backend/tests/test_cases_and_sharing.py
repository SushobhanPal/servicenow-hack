from fastapi.testclient import TestClient

from tests.conftest import login_and_get_headers


def _create_triaged_session(
    client: TestClient,
    student_headers: dict[str, str],
    concern_text: str,
) -> tuple[str, str]:
    session_id = client.post("/api/v1/chat/sessions", json={}, headers=student_headers).json()["id"]
    client.post(
        f"/api/v1/chat/sessions/{session_id}/messages",
        json={"content": concern_text},
        headers=student_headers,
    )
    triage = client.post(
        "/api/v1/triage/analyze",
        json={"session_id": session_id},
        headers=student_headers,
    )
    assert triage.status_code == 200
    return session_id, triage.json()["id"]


def test_case_creation_requires_confirmation_and_generates_unique_ref(client: TestClient) -> None:
    s1_headers = login_and_get_headers(client, "STU-1001")
    session_id, assessment_id = _create_triaged_session(
        client,
        s1_headers,
        "I am stressed and anxious about upcoming coursework.",
    )

    # Without explicit confirmation -> rejected
    unconfirmed = client.post(
        f"/api/v1/chat/sessions/{session_id}/support-cases",
        json={"confirm_submission": False, "triage_assessment_id": assessment_id},
        headers=s1_headers,
    )
    assert unconfirmed.status_code == 422

    # Confirmed -> created with unique CASE-PS1-XXXXXX reference
    created = client.post(
        f"/api/v1/chat/sessions/{session_id}/support-cases",
        json={"confirm_submission": True, "triage_assessment_id": assessment_id},
        headers=s1_headers,
    )
    assert created.status_code == 201
    case_data = created.json()
    assert case_data["case_reference"].startswith("CASE-PS1-")
    assert case_data["primary_department_code"] == "MENTAL_HEALTH"

    # Second submission creates a different unique reference
    created_2 = client.post(
        f"/api/v1/chat/sessions/{session_id}/support-cases",
        json={
            "confirm_submission": True,
            "triage_assessment_id": assessment_id,
            "chosen_department_code": "ACADEMIC_WELFARE",
        },
        headers=s1_headers,
    )
    assert created_2.status_code == 201
    assert created_2.json()["case_reference"] != case_data["case_reference"]
    assert created_2.json()["primary_department_code"] == "ACADEMIC_WELFARE"


def test_student_ownership_and_department_access_isolation(client: TestClient) -> None:
    s1_headers = login_and_get_headers(client, "STU-1001")
    s2_headers = login_and_get_headers(client, "STU-1002")
    mh_headers = login_and_get_headers(client, "STAFF-MH-01")
    fin_headers = login_and_get_headers(client, "STAFF-FA-01")

    session_id, assessment_id = _create_triaged_session(
        client,
        s1_headers,
        "I am having severe anxiety and panic attacks.",
    )
    case_ref = client.post(
        f"/api/v1/chat/sessions/{session_id}/support-cases",
        json={"confirm_submission": True, "triage_assessment_id": assessment_id},
        headers=s1_headers,
    ).json()["case_reference"]

    # Another student knowing the case_reference MUST NOT gain access
    assert client.get(f"/api/v1/student/cases/{case_ref}", headers=s2_headers).status_code == 403

    # Mental Health staff CAN view the case
    mh_detail = client.get(f"/api/v1/departments/me/cases/{case_ref}", headers=mh_headers)
    assert mh_detail.status_code == 200

    # Financial Aid staff (unrelated department) MUST NOT view the case even with case_reference
    assert client.get(f"/api/v1/departments/me/cases/{case_ref}", headers=fin_headers).status_code == 403
    assert (
        client.post(
            f"/api/v1/departments/me/cases/{case_ref}/updates",
            json={"content": "Unauthorized note", "visibility": "SHARED_DEPARTMENTS"},
            headers=fin_headers,
        ).status_code
        == 403
    )


def test_multi_department_case_sharing_and_note_visibility(client: TestClient) -> None:
    s1_headers = login_and_get_headers(client, "STU-1001")
    mh_headers = login_and_get_headers(client, "STAFF-MH-01")
    ac_headers = login_and_get_headers(client, "STAFF-AC-01")

    session_id, assessment_id = _create_triaged_session(
        client,
        s1_headers,
        "I am struggling with anxiety and feeling overwhelmed.",
    )
    created = client.post(
        f"/api/v1/chat/sessions/{session_id}/support-cases",
        json={"confirm_submission": True, "triage_assessment_id": assessment_id},
        headers=s1_headers,
    ).json()
    case_ref = created["case_reference"]
    case_id = created["id"]

    # Mental Health adds an INTERNAL_DEPARTMENT note (private to Mental Health)
    client.post(
        f"/api/v1/departments/me/cases/{case_ref}/updates",
        json={
            "content": "Private MH clinical intake coordination note.",
            "visibility": "INTERNAL_DEPARTMENT",
        },
        headers=mh_headers,
    )

    # Mental Health adds Academic Support as an authorized participant on the SAME case
    share_resp = client.post(
        f"/api/v1/departments/me/cases/{case_ref}/participants",
        json={
            "department_code": "ACADEMIC_WELFARE",
            "reason": "Student also needs exam extension advising.",
        },
        headers=mh_headers,
    )
    assert share_resp.status_code == 200

    # Mental Health posts a SHARED_DEPARTMENTS update
    client.post(
        f"/api/v1/departments/me/cases/{case_ref}/updates",
        json={
            "content": "Student requested extension guidance without repeating mental health details.",
            "visibility": "SHARED_DEPARTMENTS",
        },
        headers=mh_headers,
    )

    # Academic Support now accesses the SAME centralized case ID & reference
    ac_detail = client.get(f"/api/v1/departments/me/cases/{case_ref}", headers=ac_headers)
    assert ac_detail.status_code == 200
    ac_data = ac_detail.json()
    assert ac_data["id"] == case_id

    ac_contents = [a["content"] for a in ac_data["activities"]]
    # Shared note IS visible to Academic Support
    assert any("extension guidance" in c for c in ac_contents)
    # Private MH internal note is NOT exposed to Academic Support
    assert not any("Private MH clinical" in c for c in ac_contents)

    # Student views case: sees student-visible updates only, never internal or shared staff notes
    student_detail = client.get(f"/api/v1/student/cases/{case_ref}", headers=s1_headers).json()
    student_contents = [u["content"] for u in student_detail["updates"]]
    assert not any("Private MH clinical" in c for c in student_contents)
    assert not any("extension guidance" in c for c in student_contents)
    assert len(student_detail["participating_departments"]) >= 2


def test_multiple_student_chats_visible_in_centralized_case_token(client: TestClient) -> None:
    s1_headers = login_and_get_headers(client, "STU-1001")
    mh_headers = login_and_get_headers(client, "STAFF-MH-01")
    ac_headers = login_and_get_headers(client, "STAFF-AC-01")
    fin_headers = login_and_get_headers(client, "STAFF-FA-01")

    # Student creates two separate chat sessions
    s1_id, _ = _create_triaged_session(
        client,
        s1_headers,
        "I am suffering from stress and anxiety.",
    )
    s2_id, a2_id = _create_triaged_session(
        client,
        s1_headers,
        "I am also struggling with my academic exam deadlines.",
    )

    # ChatSessionDetail restores latest_triage when switching sessions
    s1_detail = client.get(f"/api/v1/chat/sessions/{s1_id}", headers=s1_headers)
    assert s1_detail.status_code == 200
    assert s1_detail.json()["latest_triage"] is not None

    # Student submits case from session 2
    case_ref = client.post(
        f"/api/v1/chat/sessions/{s2_id}/support-cases",
        json={
            "confirm_submission": True,
            "triage_assessment_id": a2_id,
            "chosen_department_code": "MENTAL_HEALTH",
        },
        headers=s1_headers,
    ).json()["case_reference"]

    # Share with Academic Support
    client.post(
        f"/api/v1/departments/me/cases/{case_ref}/participants",
        json={"department_code": "ACADEMIC_WELFARE", "reason": "Academic + stress overlap"},
        headers=mh_headers,
    )

    # Both authorized departments see ALL of the student's chat sessions in the case token
    for hdr in (mh_headers, ac_headers):
        detail = client.get(f"/api/v1/departments/me/cases/{case_ref}", headers=hdr)
        assert detail.status_code == 200
        sessions = detail.json()["student_chat_sessions"]
        assert len(sessions) == 2
        all_msgs = [m["content"] for s in sessions for m in s["messages"]]
        assert any("stress and anxiety" in c for c in all_msgs)
        assert any("academic exam deadlines" in c for c in all_msgs)

    # Unrelated department still blocked
    assert client.get(f"/api/v1/departments/me/cases/{case_ref}", headers=fin_headers).status_code == 403

