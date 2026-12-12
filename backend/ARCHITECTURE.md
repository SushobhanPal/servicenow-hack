# Student Triage & Routing Platform (PS-1) — Backend Architecture

> **Scope**: FastAPI + Neon PostgreSQL backend architecture for the University Student Triage & Routing Platform (PS-1), featuring an empathetic intake chatbot (Groq), a Triage & Workflow Agent (OpenAI), emergency queue prioritization, and sequential multi-department collaboration on a single centralized support case.

---

## 1. Project Overview

### What the System Does
The platform enables university students to describe their concerns once in an empathetic chat interface, automatically routes the issue to all relevant university departments with an ordered sequential workflow, pins emergencies to the top of department queues, and lets authorized departments collaborate on **one centralized Support Case** (`CASE-PS1-XXXXXX`).

### Problem It Solves
- Students often face interconnected problems (e.g., mental distress + exam deadlines + hostel/medical issues) and shouldn't have to repeat their story to separate offices.
- Departments need clear ownership and ordering (who acts first, who waits, and when to hand off) without duplicating tickets or leaking private department notes.

### Primary Users
- **Students (`STUDENT`)**: Register via `/signup`, chat with the empathetic intake bot, submit centralized cases (even after 1 message), and track live workflow progress.
- **Department Staff (`DEPARTMENT_STAFF`)**: View department-scoped queues (emergencies pinned first), see whether a case is `YOUR_TURN` or `PENDING_PREVIOUS`, complete their workflow step and hand off to the next department, and collaborate via visibility-scoped notes.
- **Administrators (`ADMIN`)**: Manage departments, services, routing rules, staff accounts, user activation, and cross-department case oversight.

### Overall Backend Responsibilities
1. **Authentication & RBAC**: Argon2 password hashing, HS256 JWT tokens, token revocation (`revoked_tokens`), and strict 3-role + department-membership authorization.
2. **Empathetic Intake & Silent Summarization**: Ask up to 5 gentle clarifying questions (`MAX_INTAKE_QUESTIONS=5`), stop early when clear (or when the student clicks Confirm after 1+ message), and silently summarize the concern.
3. **Agent Triage & Workflow Planning**: Detect emergencies (`is_emergency`), identify all involved departments, and build an ordered `CaseWorkflowStep` pipeline.
4. **Centralized Multi-Department Case Execution**: Store one `SupportCase`, link and notify only involved departments, sort queues with emergencies at the top, and handle sequential step handoffs.

---

## 2. Technology Stack

| Component | Technology |
|---|---|
| **API Framework** | FastAPI (`0.115+`), Uvicorn |
| **Language & Validation** | Python `3.11+`, Pydantic v2, `pydantic-settings` |
| **ORM & Migrations** | SQLAlchemy `2.x`, Alembic |
| **Database** | Neon Serverless PostgreSQL (`psycopg[binary]` 3.x) |
| **Security** | `argon2-cffi`, `PyJWT` (HS256) |
| **LLM Integration** | `httpx` OpenAI-compatible client (**Groq** for intake chat, **OpenAI** for Triage & Workflow Agent, plus `MockLLMProvider`) |
| **Testing** | Pytest (isolated in-memory SQLite test harness) |

---

## 3. High-Level System Architecture

```mermaid
flowchart TB
    FE["React + TypeScript + Vite Frontend<br/>(http://localhost:5173)"] -->|"REST JSON + Bearer JWT"| API["FastAPI Backend<br/>(/api/v1)"]
    API -->|"CHAT_LLM_PROVIDER (Groq)"| CHAT["Empathetic Intake Chatbot<br/>(1-5 Questions + Silent Summary)"]
    API -->|"AGENT_LLM_PROVIDER (OpenAI)"| AGENT["Triage & Workflow Agent<br/>(Emergency + Involved Depts + Steps)"]
    API -->|"SQLAlchemy 2.x + Psycopg 3"| DB[("Neon Serverless PostgreSQL<br/>17 Tables")]
```

---

## 4. Backend Folder Structure

```text
backend/
├── alembic.ini
├── pytest.ini
├── requirements.txt
├── ARCHITECTURE.md
├── README.md
├── .env.example
├── migrations/
│   └── versions/
│       ├── 70cef82f6a4a_initial_schema.py
│       ├── 2a91c4e8f002_three_role_enum.py
│       └── 3b7d9e1f2a10_workflow_and_emergency_queue.py
├── scripts/
│   ├── seed_departments.py
│   ├── init_accounts.py
│   ├── seed_all.py
│   ├── seed_demo_users.py
│   └── verify_neon_integration.py
├── tests/
│   ├── conftest.py
│   ├── test_auth.py
│   ├── test_chat_triage.py
│   ├── test_cases_and_sharing.py
│   ├── test_admin_and_e2e.py
│   ├── test_api_docs_and_filters.py
│   └── test_workflow_and_emergency.py
└── app/
    ├── main.py
    ├── api/
    │   ├── deps.py
    │   └── v1/
    │       ├── router.py
    │       ├── auth.py
    │       ├── chat.py
    │       ├── triage.py
    │       ├── student_cases.py
    │       ├── department_cases.py
    │       ├── notifications.py
    │       └── admin.py
    ├── core/
    │   ├── config.py
    │   ├── database.py
    │   ├── security.py
    │   ├── exceptions.py
    │   └── logging.py
    ├── integrations/llm/
    │   ├── base.py
    │   ├── factory.py
    │   ├── http_provider.py
    │   └── mock_provider.py
    ├── middleware/
    │   ├── request_context.py
    │   └── error_handler.py
    ├── models/
    │   ├── enums.py
    │   ├── mixins.py
    │   ├── user.py
    │   ├── chat.py
    │   ├── triage.py
    │   ├── department.py
    │   ├── support_case.py
    │   ├── case_activity.py
    │   ├── notification.py
    │   └── audit_log.py
    ├── schemas/
    │   ├── common.py
    │   ├── auth.py
    │   ├── chat.py
    │   ├── triage.py
    │   ├── department.py
    │   └── support_case.py
    └── services/
        ├── auth_service.py
        ├── chat_service.py
        ├── triage_service.py
        ├── recommendation_service.py
        ├── case_service.py
        ├── assignment_service.py
        ├── admin_service.py
        ├── notification_service.py
        └── audit_service.py
```

### Module Responsibilities
- **`api/v1/`**: Thin HTTP route handlers, request/response validation, and role dependencies (`require_roles`, `get_chat_llm`, `get_agent_llm`).
- **`services/`**: All business rules, workflow state transitions, queue sorting, and atomic DB transactions.
- **`integrations/llm/`**: Provider-agnostic LLM adapters for Groq, OpenAI, generic HTTP, and deterministic local mock.
- **`models/` & `schemas/`**: Strict separation between SQLAlchemy ORM tables and Pydantic v2 API contracts.

---

## 5. Authentication Architecture

### Implementation Details
- **3 Strict Roles (`UserRole`)**: `STUDENT`, `DEPARTMENT_STAFF`, `ADMIN`.
- **Separated Portal Enforcement**: `POST /api/v1/auth/login` accepts an optional `expected_role` so logging into the wrong portal (e.g., a Student using `/login/staff`) is rejected with `403 Forbidden`.
- **Public Registration**: `POST /api/v1/auth/register` always creates a `STUDENT` account. Staff accounts are created only by `ADMIN` via `POST /api/v1/admin/staff` or `scripts/init_accounts.py`.
- **Token Revocation**: `POST /api/v1/auth/logout` records the JWT `jti` in `revoked_tokens`.

### Authentication Sequence Diagram

```mermaid
sequenceDiagram
    participant U as Client
    participant API as FastAPI /auth
    participant DB as PostgreSQL
    U->>API: POST /api/v1/auth/login (identifier, password, expected_role)
    API->>DB: Lookup User by email or university_id
    API->>API: Verify Argon2 hash & check expected_role
    API-->>U: 200 OK { access_token (JWT + jti), user }
    U->>API: GET /api/v1/auth/me (Authorization: Bearer JWT)
    API->>DB: Verify jti not in revoked_tokens & user.is_active
    API-->>U: 200 OK { user, departments }
```

---

## 6. Dual-LLM Chat & Agent Integration

### Component Breakdown (`app/integrations/llm/`)
- **`factory.py`**:
  - `get_chat_llm_provider()` resolves `CHAT_LLM_PROVIDER` (`groq` → `openai` → `http` → `mock`).
  - `get_agent_llm_provider()` resolves `AGENT_LLM_PROVIDER` (`openai` → `groq` → `http` → `mock`).
- **`http_provider.py`**: Shared OpenAI-compatible JSON-mode client (`HTTPExternalLLMProvider`) parameterized per provider (`GROQ_*`, `OPENAI_*`, or `LLM_*`).
- **`mock_provider.py`**: Deterministic offline provider (`MockLLMProvider`) simulating both the 5-question empathetic intake and multi-department workflow generation.

### Intake & Summarization Rules
- `ChatSession` tracks `intake_phase` (`GATHERING_INFO` → `SUMMARIZED` → `CASE_SUBMITTED`), `questions_asked_count` (0–5), and `problem_summary`.
- The intake chatbot asks **at most 1 gentle clarifying question per turn** (up to `MAX_INTAKE_QUESTIONS=5`, stopping earlier if clear) and **never mentions** internal summarization, triage, or agents to the student.
- If the student clicks **Confirm & Submit** early (even after **1 message**), `case_service.create_support_case` automatically runs `analyze_session_concern` so the workflow is still generated seamlessly.

### Chat & Agent Sequence Diagram

```mermaid
sequenceDiagram
    participant S as Student
    participant ChatSvc as chat_service.py
    participant Groq as Chat LLM (Groq)
    participant OpenAI as Agent LLM (OpenAI)
    participant DB as PostgreSQL

    S->>ChatSvc: POST /chat/sessions/{id}/messages
    ChatSvc->>Groq: conduct_intake_turn(history, questions_asked_count, max=5)
    Groq-->>ChatSvc: { student_reply, asked_followup_question, ready_for_triage, problem_summary }
    ChatSvc->>DB: Save message + silent problem_summary
    alt ready_for_triage == true
        ChatSvc->>OpenAI: analyze_concern(problem_summary, history, active_departments)
        OpenAI-->>ChatSvc: { is_emergency, involved_department_codes, workflow_steps, ... }
        ChatSvc->>DB: Save TriageAssessment (intake_phase = SUMMARIZED)
    end
    ChatSvc-->>S: ChatMessageExchangeResponse (+ latest_triage if ready)
```

---

## 7. Triage, Emergency Detection & Workflow Flowchart

```mermaid
flowchart TD
    SUM["Silent Problem Summary"] --> AG["Triage & Workflow Agent (OpenAI)"]
    AG --> RULES["Apply DB RoutingRule Overrides & Safety Checks"]
    RULES --> EMG{"is_emergency == true?"}
    EMG -- Yes --> PIN["Set is_emergency=true, urgency=HIGH<br/>requires_human_review=true"]
    EMG -- No --> STD["Keep Agent urgency & review flag"]
    PIN --> WF["Normalize Involved Departments &<br/>Ordered Workflow Steps (Step 1..N)"]
    STD --> WF
    WF --> OUT["Save TriageAssessment + Recommendations"]
```

---

## 8. Department Architecture

### Seeded Departments (`scripts/seed_departments.py`)

| Code | Department Name |
|---|---|
| `ACADEMIC_WELFARE` | Academic Welfare Department |
| `MENTAL_HEALTH` | Mental Health & Counselling Department |
| `FINANCIAL_AID` | Financial Aid & Scholarship Department |
| `GRIEVANCE_REDRESSAL` | Grievance Redressal Department |
| `HEALTH_MEDICAL` | Health & Medical Support Department |
| `HOSTEL_ACCOMMODATION` | Hostel & Accommodation Department |
| `CAREER_PLACEMENT` | Career Development & Placement Department |
| `WOMEN_GENDER_WELFARE` | Women & Gender Welfare Department |
| `SPORTS_CULTURE` | Sports, Culture & Student Engagement Department |
| `INCLUSIVITY_SAFETY` | Inclusivity, Safety & Social Welfare Department |

Admins can add more departments, services, and routing rules dynamically via `/api/v1/admin/departments` and `/api/v1/admin/routing-rules`.

---

## 9. Centralized Support Case & Sequential Workflow Architecture

### Queue Priority Ordering (`list_department_cases`)
Department queues are sorted deterministically so urgent and actionable work surfaces first:
1. **`is_emergency == True`** (Emergency cases always pinned to the top)
2. **`my_department_step_status == "YOUR_TURN"`** (Active step owned by the staff member's department)
3. **Urgency** (`HIGH` > `MEDIUM` > `LOW`)
4. **Newest first** (`created_at DESC`)

### Sequential Multi-Department Workflow Sequence Diagram

```mermaid
sequenceDiagram
    participant S as Student
    participant API as case_service.py
    participant D1 as Step 1 Dept (e.g. Mental Health)
    participant D2 as Step 2 Dept (e.g. Academic Welfare)

    S->>API: POST /chat/sessions/{id}/support-cases (confirm_submission=true)
    API-->>D1: Link & Notify (Step 1 ACTIVE - Your Turn)
    API-->>D2: Link & Notify (Step 2 PENDING - Waiting on Step 1)
    Note over D2: Dashboard shows "Pending at Mental Health"
    D1->>API: POST /departments/me/cases/{ref}/workflow/complete-step
    API-->>D1: Step 1 -> COMPLETED
    API-->>D2: Step 2 -> ACTIVE + Notification ("Your Turn")
    API-->>S: Notification ("Case moved to Academic Welfare")
    D2->>API: POST /departments/me/cases/{ref}/workflow/complete-step
    API-->>S: Case -> RESOLVED (All steps COMPLETED)
```

---

## 10. Multi-Department Collaboration & Visibility

- **Single Centralized Record**: Every case has one `SupportCase` row (`CASE-PS1-XXXXXX`). Departments collaborate via `case_departments`, `case_workflow_steps`, `case_participants`, `case_assignments`, and `case_activities`.
- **Strict Access Isolation**: Only departments in `case_departments` (or explicit `case_participants`) and `ADMIN` can view or act on the case; unrelated departments receive `403 Forbidden`.
- **Activity Visibility**:
  - `INTERNAL_DEPARTMENT`: Visible only to the authoring department (and Admin).
  - `SHARED_DEPARTMENTS`: Visible to all participating departments on the case (and Admin).
  - `STUDENT_VISIBLE`: Visible to the student and participating departments.

---

## 11. Database Architecture (17 Tables)

### Entity Summary
- **Auth & Users**: `users`, `revoked_tokens`
- **Chat & Triage**: `chat_sessions`, `chat_messages`, `triage_assessments`
- **Departments & Routing**: `departments`, `department_memberships`, `department_services`, `routing_rules`
- **Cases & Workflow**: `support_cases`, `case_workflow_steps`, `case_departments`, `case_participants`, `case_assignments`, `case_activities`
- **System**: `notifications`, `audit_logs`

### PostgreSQL ER Diagram

```mermaid
erDiagram
    users ||--o{ chat_sessions : owns
    users ||--o{ support_cases : submits
    users ||--o{ department_memberships : belongs_to
    departments ||--o{ department_memberships : has
    departments ||--o{ department_services : offers
    departments ||--o{ routing_rules : targets
    chat_sessions ||--o{ chat_messages : contains
    chat_sessions ||--o{ triage_assessments : produces
    support_cases ||--o{ case_workflow_steps : executes
    departments ||--o{ case_workflow_steps : owns_step
    support_cases ||--o{ case_departments : links
    departments ||--o{ case_departments : participates_in
    support_cases ||--o{ case_participants : grants_access
    support_cases ||--o{ case_assignments : assigns
    support_cases ||--o{ case_activities : logs
    support_cases ||--o{ notifications : triggers
```

---

## 12. API Documentation (`/api/v1`)

Interactive OpenAPI/Swagger docs are served at `http://localhost:8000/docs`:

- **Health**: `GET /health`
- **Auth (`/auth`)**: `POST /register`, `POST /login`, `GET /me`, `POST /logout`
- **Chat (`/chat`)**: `POST /sessions`, `GET /sessions`, `GET /sessions/{session_id}`, `DELETE /sessions/{session_id}`, `POST /sessions/{session_id}/messages`, `GET /sessions/{session_id}/messages`
- **Triage (`/triage`)**: `POST /analyze`, `GET /{assessment_id}`, `GET /{assessment_id}/recommendations`
- **Student Cases**: `POST /chat/sessions/{session_id}/support-cases`, `GET /student/cases`, `GET /student/cases/{case_reference}`
- **Department Dashboards & Workflow (`/departments`)**:
  - `GET /`
  - `GET /me/cases` (supports `status`, `urgency`, `department_code`, `overdue_only`, `emergency_only`)
  - `GET /{department_code}/cases`
  - `GET /me/cases/{case_reference}`
  - `POST /me/cases/{case_reference}/assign`
  - `POST /me/cases/{case_reference}/updates`
  - `PATCH /me/cases/{case_reference}/status`
  - `POST /me/cases/{case_reference}/participants`
  - `POST /me/cases/{case_reference}/workflow/complete-step`
- **Notifications (`/notifications`)**: `GET /`, `PATCH /{notification_id}/read`
- **Admin (`/admin`)**: `GET/POST /departments`, `PATCH /departments/{id}`, `POST /departments/{id}/services`, `POST /departments/{id}/memberships`, `GET/POST /routing-rules`, `GET/POST /users`, `POST /staff`, `PATCH /users/{id}/activation`, `GET /reports/summary`

---

## 13. Security Architecture

- Passwords hashed with **Argon2** (`argon2-cffi`).
- Stateless **HS256 JWT** checked against `revoked_tokens` on every authenticated request.
- Knowing a `case_reference` never grants access; department membership or explicit `CaseParticipant` authorization is verified on every staff endpoint.
- Audit events (`audit_logs`) record logins, case creation, workflow handoffs, sharing, and admin actions.

---

## 14. Error Handling and Reliability

- `RequestContextMiddleware` attaches `X-Request-ID` and logs method, path, status, and duration.
- Custom exceptions (`AuthenticationError`, `PermissionDeniedError`, `NotFoundError`, `ConflictError`, `ValidationAppError`) return consistent JSON error payloads.
- External LLM calls (`Groq` / `OpenAI`) catch HTTP/validation errors and return safe fallbacks (`is_fallback=true`, `requires_human_review=true`) rather than crashing student requests.

---

## 15. Configuration and Deployment

### Environment Configuration (`backend/.env`)
- `DATABASE_URL`: Neon PostgreSQL connection string (`postgresql+psycopg://...` or `postgresql://...`)
- `JWT_SECRET_KEY`: Random secret (>= 32 chars)
- `CHAT_LLM_PROVIDER`: `groq` | `openai` | `http` | `mock`
- `AGENT_LLM_PROVIDER`: `openai` | `groq` | `http` | `mock`
- `GROQ_API_KEY`, `GROQ_MODEL` (default `llama-3.3-70b-versatile`)
- `OPENAI_API_KEY`, `OPENAI_MODEL` (default `gpt-4o-mini`)
- `MAX_INTAKE_QUESTIONS`: `5`
- `CORS_ORIGINS`: Comma-separated frontend origins

### Migrations, Seeding & Local Execution
```bash
cd backend
source .venv/bin/activate
alembic upgrade head
python3 scripts/seed_departments.py
python3 scripts/init_accounts.py --with-staff
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

---

## 16. Testing Architecture

### Pytest Setup (`tests/conftest.py`)
- Uses an isolated in-memory SQLite database (`StaticPool`) and overrides `get_chat_llm`, `get_agent_llm`, and `get_llm` with `MockLLMProvider` so tests never touch Neon or spend external API credits.

### Implemented Test Suites
- `tests/test_auth.py` — Registration, portal role enforcement, JWT revocation.
- `tests/test_chat_triage.py` — Chat lifecycle, triage recommendations, LLM fallback.
- `tests/test_cases_and_sharing.py` — Case creation, department isolation, visibility, multi-chat context.
- `tests/test_admin_and_e2e.py` — Admin department/routing/staff management and end-to-end flow.
- `tests/test_api_docs_and_filters.py` — OpenAPI docs, health check, department filters.
- `tests/test_workflow_and_emergency.py` — 1-message early confirm, 5-question cap, emergency queue pinning, sequential step handoff, and student workflow visibility.

### Verification Status
- `pytest`: **18 passed** (all 6 suites).
- `alembic upgrade head`: Applied up to `3b7d9e1f2a10` on Neon PostgreSQL.
