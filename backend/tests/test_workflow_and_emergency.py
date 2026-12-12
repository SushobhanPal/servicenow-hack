from fastapi.testclient import TestClient

from tests.conftest import login_and_get_headers


def test_intake_chatbot_up_to_five_questions_and_early_confirm(client: TestClient) -> None:
    s1_headers = login_and_get_headers(client, "STU-1001")
    session_id = client.post("/api/v1/chat/sessions", json={}, headers=s1_headers).json()["id"]

    # Send 1 short message -> chatbot asks a clarifying question empathetically
    msg1 = client.post(
        f"/api/v1/chat/sessions/{session_id}/messages",
        json={"content": "I am having a hard time lately."},
        headers=s1_headers,
    )
    assert msg1.status_code == 201
    ex1 = msg1.json()
    assert ex1["questions_asked_count"] == 1
    assert ex1["ready_for_triage"] is False
    # Silent summarization must not leak internal routing wording to the student
    assert "summarizing for the agent" not in ex1["assistant_message"]["content"].lower()

    # Student can click Confirm & Submit immediately even after 1 message
    case_resp = client.post(
        f"/api/v1/chat/sessions/{session_id}/support-cases",
        json={"confirm_submission": True},
        headers=s1_headers,
    )
    assert case_resp.status_code == 201, case_resp.text
    case_data = case_resp.json()
    assert case_data["case_reference"].startswith("CASE-PS1-")
    assert len(case_data["workflow_steps"]) >= 1


def test_emergency_pushed_to_top_and_sequential_handoff_workflow(client: TestClient) -> None:
    s1_headers = login_and_get_headers(client, "STU-1001")
    ac_headers = login_and_get_headers(client, "STAFF-AC-01")
    mh_headers = login_and_get_headers(client, "STAFF-MH-01")
    fa_headers = login_and_get_headers(client, "STAFF-FA-01")

    # 1. Create a normal (non-emergency) Academic Welfare case first
    s_norm = client.post("/api/v1/chat/sessions", json={}, headers=s1_headers).json()["id"]
    client.post(
        f"/api/v1/chat/sessions/{s_norm}/messages",
        json={
            "content": (
                "I need help planning my coursework schedule for next semester and "
                "getting tutoring for calculus."
            )
        },
        headers=s1_headers,
    )
    norm_case = client.post(
        f"/api/v1/chat/sessions/{s_norm}/support-cases",
        json={"confirm_submission": True},
        headers=s1_headers,
    ).json()
    assert norm_case["is_emergency"] is False

    # 2. Create an EMERGENCY multi-department case (Mental Health + Academic Welfare)
    s_emg = client.post("/api/v1/chat/sessions", json={}, headers=s1_headers).json()["id"]
    msg_emg = client.post(
        f"/api/v1/chat/sessions/{s_emg}/messages",
        json={
            "content": (
                "I am having severe panic attacks and crisis "
                "over my upcoming exam deadline tomorrow."
            )
        },
        headers=s1_headers,
    )
    assert msg_emg.status_code == 201, msg_emg.text
    assert msg_emg.json()["ready_for_triage"] is True
    triage = msg_emg.json()["latest_triage"]
    assert triage is not None
    assert triage["is_emergency"] is True
    assert triage["urgency"] == "HIGH"
    assert len(triage["workflow_steps"]) >= 2

    emg_case = client.post(
        f"/api/v1/chat/sessions/{s_emg}/support-cases",
        json={"confirm_submission": True},
        headers=s1_headers,
    ).json()
    emg_ref = emg_case["case_reference"]
    assert emg_case["is_emergency"] is True
    assert emg_case["workflow_steps"][0]["department_code"] == "MENTAL_HEALTH"
    assert emg_case["workflow_steps"][0]["status"] == "ACTIVE"
    assert emg_case["workflow_steps"][1]["department_code"] == "ACADEMIC_WELFARE"
    assert emg_case["workflow_steps"][1]["status"] == "PENDING"

    # 3. Emergency case must be pushed to the TOP of Academic Welfare's queue
    ac_queue = client.get("/api/v1/departments/ACADEMIC_WELFARE/cases", headers=ac_headers).json()
    assert ac_queue[0]["case_reference"] == emg_ref
    assert ac_queue[0]["is_emergency"] is True
    assert ac_queue[0]["my_department_step_status"] == "PENDING_PREVIOUS"

    # Unrelated Financial Aid department must NOT see the case (403)
    assert client.get(f"/api/v1/departments/me/cases/{emg_ref}", headers=fa_headers).status_code == 403

    # Step 2 (Academic Welfare) cannot complete Step 1 before Mental Health finishes
    premature = client.post(
        f"/api/v1/departments/me/cases/{emg_ref}/workflow/complete-step",
        json={"handoff_notes": "Trying early"},
        headers=ac_headers,
    )
    assert premature.status_code == 403

    # 4. Mental Health completes Step 1 and hands off to Academic Welfare (Step 2)
    handoff = client.post(
        f"/api/v1/departments/me/cases/{emg_ref}/workflow/complete-step",
        json={"handoff_notes": "Counselling intake completed; please grant exam deferral."},
        headers=mh_headers,
    )
    assert handoff.status_code == 200
    steps = handoff.json()["workflow_steps"]
    assert steps[0]["status"] == "COMPLETED"
    assert steps[1]["status"] == "ACTIVE"
    assert handoff.json()["current_step_order"] == 2

    # Academic Welfare now sees YOUR_TURN on their dashboard
    ac_queue_after = client.get("/api/v1/departments/ACADEMIC_WELFARE/cases", headers=ac_headers).json()
    emg_row = next(c for c in ac_queue_after if c["case_reference"] == emg_ref)
    assert emg_row["my_department_step_status"] == "YOUR_TURN"

    # Academic Welfare completes Step 2 -> Case is RESOLVED
    final_resp = client.post(
        f"/api/v1/departments/me/cases/{emg_ref}/workflow/complete-step",
        json={"handoff_notes": "Exam deferred by 2 weeks."},
        headers=ac_headers,
    )
    assert final_resp.status_code == 200
    assert final_resp.json()["status"] == "RESOLVED"

    # 5. Student sees complete workflow progress on their case tracker
    student_view = client.get(f"/api/v1/student/cases/{emg_ref}", headers=s1_headers).json()
    assert student_view["status"] == "RESOLVED"
    assert all(s["status"] == "COMPLETED" for s in student_view["workflow_steps"])
