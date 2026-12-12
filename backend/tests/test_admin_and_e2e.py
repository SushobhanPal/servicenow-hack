from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.user import User
from tests.conftest import login_and_get_headers


def test_admin_department_routing_rules_and_staff_lifecycle(
    client: TestClient,
    db_session: Session,
) -> None:
    admin_headers = login_and_get_headers(client, "ADMIN-01", "AdminPassword123!")

    # Create a new department dynamically (not hardcoded)
    dept_resp = client.post(
        "/api/v1/admin/departments",
        json={
            "code": "CAREER_SERVICES",
            "name": "Career & Employability Services",
            "description": "Internship, CV, and career advising.",
            "eligibility_info": "All enrolled students and recent graduates.",
            "estimated_waiting_time": "2 business days",
            "services": [
                {
                    "name": "Career Coaching",
                    "description": "1-to-1 career planning session.",
                }
            ],
        },
        headers=admin_headers,
    )
    assert dept_resp.status_code == 201
    dept_id = dept_resp.json()["id"]

    # Update department waiting time
    patch_resp = client.patch(
        f"/api/v1/admin/departments/{dept_id}",
        json={"estimated_waiting_time": "1 business day"},
        headers=admin_headers,
    )
    assert patch_resp.status_code == 200
    assert patch_resp.json()["estimated_waiting_time"] == "1 business day"

    # Create a routing rule mapping CAREER_PLACEMENT + keyword 'internship' -> CAREER_SERVICES
    rule_resp = client.post(
        "/api/v1/admin/routing-rules",
        json={
            "name": "Internship Career Routing",
            "concern_category": "CAREER_PLACEMENT",
            "min_urgency": "LOW",
            "target_department_code": "CAREER_SERVICES",
            "priority": 5,
            "keywords": ["internship"],
        },
        headers=admin_headers,
    )
    assert rule_resp.status_code == 201

    # Verify student triage uses the newly configured DB department & routing rule
    s1_headers = login_and_get_headers(client, "STU-1001")
    session_id = client.post("/api/v1/chat/sessions", json={}, headers=s1_headers).json()["id"]
    triage_resp = client.post(
        "/api/v1/triage/analyze",
        json={
            "session_id": session_id,
            "concern_text": "I need help preparing for my summer internship interviews.",
        },
        headers=s1_headers,
    )
    assert triage_resp.status_code == 200
    assert triage_resp.json()["suggested_department_code"] == "CAREER_SERVICES"

    # Admin creates a Department Staff account with auto-generated temporary password
    staff_resp = client.post(
        "/api/v1/admin/staff",
        json={
            "full_name": "Career Advisor One",
            "login_id": "STF-CAR-01",
            "email": "career.advisor@university.example.edu",
            "department_code": "CAREER_SERVICES",
            "title": "Career Advisor",
            "is_lead": True,
        },
        headers=admin_headers,
    )
    assert staff_resp.status_code == 201
    staff_payload = staff_resp.json()
    assert staff_payload["user"]["role"] == "DEPARTMENT_STAFF"
    assert staff_payload["user"]["departments"][0]["department_code"] == "CAREER_SERVICES"
    temp_pwd = staff_payload["generated_temporary_password"]
    assert temp_pwd and len(temp_pwd) >= 12

    # Verify Argon2 hash stored (never plaintext)
    db_staff = db_session.scalar(select(User).where(User.university_id == "STF-CAR-01"))
    assert db_staff is not None
    assert db_staff.password_hash.startswith("$argon2")
    assert db_staff.password_hash != temp_pwd

    # Duplicate login_id rejected
    dup_staff = client.post(
        "/api/v1/admin/staff",
        json={
            "full_name": "Duplicate Staff",
            "login_id": "stf-car-01",
            "email": "career.advisor2@university.example.edu",
            "department_code": "CAREER_SERVICES",
        },
        headers=admin_headers,
    )
    assert dup_staff.status_code == 409

    # New staff member can log in via DEPARTMENT_STAFF portal
    staff_login = client.post(
        "/api/v1/auth/login",
        json={
            "identifier": "STF-CAR-01",
            "password": temp_pwd,
            "expected_role": "DEPARTMENT_STAFF",
        },
    )
    assert staff_login.status_code == 200

    # Admin deactivates staff user -> disabled account cannot log in
    new_staff_id = staff_payload["user"]["id"]
    deact_resp = client.patch(
        f"/api/v1/admin/users/{new_staff_id}/activation",
        json={"is_active": False},
        headers=admin_headers,
    )
    assert deact_resp.status_code == 200
    assert deact_resp.json()["is_active"] is False

    blocked_login = client.post(
        "/api/v1/auth/login",
        json={"identifier": "STF-CAR-01", "password": temp_pwd},
    )
    assert blocked_login.status_code == 401


def test_end_to_end_multi_department_workflow(client: TestClient) -> None:
    """
    End-to-end 3-role test:
    1. Student logs in, starts chat, describes anxiety + exam difficulties.
    2. Runs triage, receives Mental Health + Academic Support recommendations.
    3. Confirms submission -> gets unique CASE-PS1-... reference.
    4. Admin views incoming high-urgency case, assigns to Mental Health staff,
       and shares the SAME case with Academic Support.
    5. Mental Health & Academic Support staff collaborate on the centralized case,
       update status through IN_PROGRESS -> RESOLVED.
    6. Student tracks status & student-visible updates without repeating their problem.
    7. Admin views summary report reflecting the centralized multi-department case.
    """
    student_headers = login_and_get_headers(client, "STU-1001")
    mh_headers = login_and_get_headers(client, "STAFF-MH-01")
    ac_headers = login_and_get_headers(client, "STAFF-AC-01")
    admin_headers = login_and_get_headers(client, "ADMIN-01", "AdminPassword123!")

    mh_user_id = client.get("/api/v1/auth/me", headers=mh_headers).json()["id"]
    ac_user_id = client.get("/api/v1/auth/me", headers=ac_headers).json()["id"]

    # 1. Student starts chat & sends message
    session_id = client.post(
        "/api/v1/chat/sessions",
        json={"title": "Urgent Wellbeing & Exam Help"},
        headers=student_headers,
    ).json()["id"]

    client.post(
        f"/api/v1/chat/sessions/{session_id}/messages",
        json={
            "content": (
                "I feel overwhelmed with anxiety and panic attacks, and I have an "
                "important exam tomorrow that I might fail."
            )
        },
        headers=student_headers,
    )

    # 2. Triage
    triage = client.post(
        "/api/v1/triage/analyze",
        json={"session_id": session_id},
        headers=student_headers,
    ).json()
    assert triage["urgency"] == "HIGH"
    assert triage["requires_human_review"] is True
    assert triage["suggested_department_code"] == "MENTAL_HEALTH"

    # 3. Confirm submission -> single centralized case
    case_created = client.post(
        f"/api/v1/chat/sessions/{session_id}/support-cases",
        json={"confirm_submission": True, "triage_assessment_id": triage["id"]},
        headers=student_headers,
    ).json()
    case_ref = case_created["case_reference"]
    assert case_created["status"] == "AWAITING_REVIEW"

    # 4. Admin filters high-urgency cases, assigns MH staff, adds Academic Support
    high_cases = client.get(
        "/api/v1/departments/me/cases?urgency=HIGH",
        headers=admin_headers,
    ).json()
    assert any(c["case_reference"] == case_ref for c in high_cases)

    assigned = client.post(
        f"/api/v1/departments/me/cases/{case_ref}/assign",
        json={
            "staff_user_id": mh_user_id,
            "task_description": "Primary wellbeing intake and support.",
        },
        headers=admin_headers,
    )
    assert assigned.status_code == 200
    assert assigned.json()["status"] == "ASSIGNED"

    shared = client.post(
        f"/api/v1/departments/me/cases/{case_ref}/participants",
        json={
            "department_code": "ACADEMIC_WELFARE",
            "staff_user_id": ac_user_id,
            "reason": "Coordinate exam deferral without making student re-explain.",
        },
        headers=admin_headers,
    )
    assert shared.status_code == 200
    assert len(shared.json()["participating_departments"]) >= 2

    # 5. Mental Health & Academic Welfare dashboards both list the SAME case
    mh_dashboard = client.get("/api/v1/departments/MENTAL_HEALTH/cases", headers=mh_headers).json()
    ac_dashboard = client.get("/api/v1/departments/ACADEMIC_WELFARE/cases", headers=ac_headers).json()
    assert any(c["case_reference"] == case_ref for c in mh_dashboard)
    assert any(c["case_reference"] == case_ref for c in ac_dashboard)

    # MH transitions to IN_PROGRESS, Academic Support adds student-visible update, MH resolves
    in_prog = client.patch(
        f"/api/v1/departments/me/cases/{case_ref}/status",
        json={
            "status": "IN_PROGRESS",
            "note": "Counsellor intake scheduled; coordinating with Academic Support.",
            "visibility": "STUDENT_VISIBLE",
        },
        headers=mh_headers,
    )
    assert in_prog.status_code == 200

    ac_update = client.post(
        f"/api/v1/departments/me/cases/{case_ref}/updates",
        json={
            "content": "Academic Support approved exam deferral guidance based on central case.",
            "visibility": "STUDENT_VISIBLE",
        },
        headers=ac_headers,
    )
    assert ac_update.status_code == 200

    resolved = client.patch(
        f"/api/v1/departments/me/cases/{case_ref}/status",
        json={
            "status": "RESOLVED",
            "note": "Both wellbeing intake and exam adjustment plan are now in place.",
            "visibility": "STUDENT_VISIBLE",
        },
        headers=mh_headers,
    )
    assert resolved.status_code == 200
    assert resolved.json()["status"] == "RESOLVED"

    # Invalid transition from RESOLVED -> NEW should fail
    bad_transition = client.patch(
        f"/api/v1/departments/me/cases/{case_ref}/status",
        json={"status": "NEW"},
        headers=mh_headers,
    )
    assert bad_transition.status_code == 422

    # 6. Student tracks progress & notifications
    student_case = client.get(f"/api/v1/student/cases/{case_ref}", headers=student_headers).json()
    assert student_case["status"] == "RESOLVED"
    assert len(student_case["updates"]) >= 4

    student_notifs = client.get("/api/v1/notifications", headers=student_headers).json()
    assert len(student_notifs) >= 1

    # 7. Admin summary report reflects 1 centralized multi-department case
    report = client.get("/api/v1/admin/reports/summary", headers=admin_headers).json()
    assert report["total_cases"] == 1
    assert report["multi_department_cases"] == 1
    assert report["cases_by_status"]["RESOLVED"] == 1
