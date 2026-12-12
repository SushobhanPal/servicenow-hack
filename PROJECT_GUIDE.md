# Student Triage & Routing Platform (PS-1) — Project Understanding & Run Guide

## 1. What This Project Is

This is a full-stack **University Student Triage & Routing Platform** built for Problem Statement 1 (PS-1). Its core goal is to solve a common university support problem: **students shouldn't have to repeat their story to multiple departments**.

1. A student chats with an **empathetic intake chatbot** (powered by **Groq** by default), which asks up to **5 clarifying questions** (or fewer if the issue is already clear) to understand the problem.
2. Behind the scenes—without exposing internal routing mechanics to the student—the chatbot summarizes the concern and passes it to the **Triage & Workflow Agent** (powered by **OpenAI** by default).
   - *(Students can also click **Confirm & Submit with Current Info** after just 1 message to proceed immediately.)*
3. The **Triage & Workflow Agent** performs three tasks:
   - **Emergency Detection & Queue Priority**: Flags urgent/crisis situations (`is_emergency=true`), tags them `EMERGENCY`, and pins them to the **top of department queues**.
   - **Department Identification & Scoped Access**: Selects all relevant departments needed to resolve the issue—**only** those departments are linked, notified, and granted access.
   - **Sequential Multi-Department Workflow**: Generates an ordered step-by-step workflow (Step 1 → Step 2 → …) across the involved departments.
4. All involved departments see the full workflow on their dashboards (e.g., Step 1 sees *Your Turn*, Step 2 sees *Pending at Step 1 Dept*). When Step 1 finishes, they click **Complete My Step & Send to Next Department**, which activates Step 2 and notifies the next department. The student can track the entire workflow live.

---

## 2. Tech Stack

| Layer | Technologies |
|---|---|
| **Frontend** | React 18, TypeScript, Vite 6, React Router v7, Axios, `lucide-react` |
| **Backend** | Python 3.11+, FastAPI, Pydantic v2 (`pydantic-settings`), Uvicorn |
| **Database & ORM** | Neon Serverless PostgreSQL, SQLAlchemy 2.x, Psycopg 3, Alembic |
| **Auth & Security** | Argon2 password hashing (`argon2-cffi`), HS256 JWT (`PyJWT`), token revocation (`RevokedToken`), role- & department-scoped access control |
| **AI / Triage** | Dual-LLM `BaseLLMProvider`: **Groq** (`CHAT_LLM_PROVIDER=groq`) for empathetic intake chat, **OpenAI** (`AGENT_LLM_PROVIDER=openai`) for Triage & Workflow Agent, with automatic fallback + `MockLLMProvider` for offline/tests |
| **Testing** | Pytest (18 isolated tests on in-memory SQLite) + live Neon integration verification |

---

## 3. High-Level Architecture

```mermaid
flowchart LR
    FE["React + TypeScript + Vite<br/>http://localhost:5173"] -->|"REST JSON + Bearer JWT"| API["FastAPI Backend<br/>http://localhost:8000/api/v1"]
    API -->|"SQLAlchemy 2.x + Psycopg 3"| DB[("Neon PostgreSQL<br/>(17 tables)")]
    API -->|"CHAT_LLM_PROVIDER (Groq)"| CHAT["Empathetic Intake Chatbot<br/>(up to 5 questions + silent summary)"]
    API -->|"AGENT_LLM_PROVIDER (OpenAI)"| AGENT["Triage & Workflow Agent<br/>(Emergency + Depts + Workflow)"]
```

### Core Design Principles

- **Three Strict Roles (`UserRole` enum)**:
  - `STUDENT`: Can register publicly at `/signup`, chat, submit cases, and track their own cases, workflow steps, and `STUDENT_VISIBLE` updates.
  - `DEPARTMENT_STAFF`: Created by an Admin (or `init_accounts.py`). Can only access cases linked to their assigned department(s) or explicit case participation (`403 Forbidden` otherwise).
  - `ADMIN`: Manages departments, services, routing rules, staff accounts, user activation, and has cross-department case oversight.
- **Separated Login Portals**: `/login/student`, `/login/staff`, `/login/admin`. Logging in through the wrong portal is rejected by the backend with `403 Forbidden`.
- **Centralized Multi-Department Cases & Sequential Workflow**:
  - Submitting a request creates **one** `SupportCase` (`CASE-PS1-XXXXXX`) with ordered `CaseWorkflowStep` rows (`Step 1` starts `ACTIVE`, `Step 2+` start `PENDING`).
  - Only involved departments are linked via `CaseDepartmentLink` and notified.
  - Completing the active step via `POST /api/v1/departments/me/cases/{case_reference}/workflow/complete-step` advances the workflow to the next department (or marks the case `RESOLVED` on the final step).
- **3-Tier Activity Visibility (`ActivityVisibility`)**:
  - `INTERNAL_DEPARTMENT`: Private to the authoring department (and Admin).
  - `SHARED_DEPARTMENTS`: Visible to all participating departments on the case (and Admin).
  - `STUDENT_VISIBLE`: Visible to the student, participating departments, and Admin.
- **Full Student Context for Staff**: Authorized staff viewing a case can see the student's chat sessions (`ChatSession` / `ChatMessage`) so the student never has to repeat their story.

---

## 4. Codebase Map

### Backend (`backend/`)

- `app/main.py` — FastAPI app factory, CORS, `RequestContextMiddleware`, exception handlers, `/health`, `/docs`.
- `app/core/`
  - `config.py` — Pydantic settings loaded from `backend/.env` (`DATABASE_URL`, `JWT_SECRET_KEY`, `CHAT_LLM_PROVIDER`, `AGENT_LLM_PROVIDER`, `GROQ_API_KEY`, `OPENAI_API_KEY`, `MAX_INTAKE_QUESTIONS`, `CORS_ORIGINS`, `SLA_OVERDUE_HOURS`).
  - `database.py`, `security.py`, `exceptions.py`, `logging.py`.
- `app/models/` — 17 SQLAlchemy models + `enums.py`:
  - **Users & Auth**: `User`, `RevokedToken`
  - **Chat & Triage**: `ChatSession` (tracks `intake_phase`, `questions_asked_count`, `problem_summary`), `ChatMessage`, `TriageAssessment` (stores `is_emergency`, `emergency_reason`, `involved_department_codes`, `workflow_plan_snapshot`)
  - **Departments & Routing**: `Department`, `DepartmentMembership`, `DepartmentService`, `RoutingRule`
  - **Cases & Workflow**: `SupportCase` (`is_emergency`, `current_step_order`), `CaseWorkflowStep`, `CaseDepartmentLink`, `CaseParticipant`, `CaseAssignment`, `CaseActivity`
  - **System**: `Notification`, `AuditLog`
- `app/api/v1/` — Route handlers mounted under `/api/v1`:
  - `auth.py`, `chat.py`, `triage.py`, `student_cases.py`, `department_cases.py` (includes `POST /departments/me/cases/{case_reference}/workflow/complete-step`), `admin.py`, `notifications.py`.
- `app/services/` — Business logic & transactional DB operations (`auth_service.py`, `chat_service.py`, `triage_service.py`, `recommendation_service.py`, `case_service.py`, `assignment_service.py`, `admin_service.py`, `notification_service.py`, `audit_service.py`).
- `app/integrations/llm/` — `base.py`, `factory.py` (`get_chat_llm_provider`, `get_agent_llm_provider`), `http_provider.py` (Groq / OpenAI / custom HTTP), `mock_provider.py`.
- `migrations/` — Alembic schema migrations (latest: `3b7d9e1f2a10_workflow_and_emergency_queue.py`).
- `scripts/` — `seed_departments.py`, `init_accounts.py`, `seed_all.py`, `seed_demo_users.py`, `verify_neon_integration.py`.
- `tests/` — 18 isolated Pytest tests using in-memory SQLite (`conftest.py`).

### Frontend (`frontend/src/`)

- `App.tsx` — React Router setup with `ProtectedRoute` role guards.
- `context/AuthContext.tsx` — Stores JWT in `sessionStorage` (`ps1_access_token`) and validates session via `GET /auth/me`.
- `services/` — `api.ts`, `authService.ts`, `chatService.ts`, `triageService.ts`, `caseService.ts` (includes `completeWorkflowStep`), `departmentService.ts`, `adminService.ts`.
- `pages/`
  - `Login.tsx`, `SignUp.tsx`
  - `StudentDashboard.tsx`, `Chat.tsx` (empathetic intake progress, 1-message quick submit, emergency & workflow preview), `MyCases.tsx` (workflow progress & emergency badges)
  - `DepartmentDashboard.tsx` (emergency-pinned queue, `Emergency only` filter, `Your Turn` vs `Pending at [Dept]` workflow status)
  - `CaseDetails.tsx` (Multi-Department Workflow Stepper + **Complete My Step & Send to Next Department** handoff)
  - `AdminDashboard.tsx`, `CoordinatorDashboard.tsx` (`/admin/cases`)
- `components/` — `Navbar.tsx`, `Sidebar.tsx`, `ProtectedRoute.tsx`, `StatusBadge.tsx` (`StatusBadge`, `UrgencyBadge`, `EmergencyBadge`, `WorkflowTurnBadge`), `Loading.tsx`, `ErrorMessage.tsx`.

---

## 5. Seeded Departments (10 Core Departments)

`seed_departments.py` (and `seed_all.py`) initializes these 10 university support departments and their routing rules:

| Code | Display Name |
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

---

## 6. How to Run the Project Locally (Linux / macOS)

> **Prerequisites**: Python 3.11+, Node.js 18+, npm, and a PostgreSQL database URL (such as [Neon](https://neon.tech) PostgreSQL).

### Step 1: Configure & Start the Backend

Open **Terminal 1**:

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Edit `backend/.env` and set:
- `DATABASE_URL` — your PostgreSQL/Neon connection string (e.g. `postgresql+psycopg://user:pass@host/dbname?sslmode=require`)
- `JWT_SECRET_KEY` — any random string of at least 32 characters
- **LLM Keys**:
  ```env
  CHAT_LLM_PROVIDER=groq
  AGENT_LLM_PROVIDER=openai
  GROQ_API_KEY=your-groq-api-key
  GROQ_MODEL=llama-3.3-70b-versatile
  OPENAI_API_KEY=your-openai-api-key
  OPENAI_MODEL=gpt-4o-mini
  ```
  *(To use OpenAI for both chat and agent, set `CHAT_LLM_PROVIDER=openai`. If keys are omitted, the backend safely falls back to `mock`.)*

Run migrations, seed the 10 departments, and initialize Admin/Staff accounts (save the generated credentials printed once in the terminal):

```bash
alembic upgrade head
python3 scripts/seed_departments.py
python3 scripts/init_accounts.py --with-staff
```

Start the FastAPI server:

```bash
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

Verify the backend:
- Health check: `http://localhost:8000/health` -> `{"status": "ok", "database": "ok"}`
- Swagger API Docs: `http://localhost:8000/docs`

### Step 2: Configure & Start the Frontend

Open **Terminal 2**:

```bash
cd frontend
cp .env.example .env
npm install
npm run dev
```

Open the app in your browser at **`http://localhost:5173`**:
- **Student Sign Up**: `http://localhost:5173/signup`
- **Student Login**: `http://localhost:5173/login/student`
- **Department Staff Login**: `http://localhost:5173/login/staff`
- **Admin Login**: `http://localhost:5173/login/admin`

---

## 7. Running Tests & Build Checks

```bash
# Backend unit & API tests (18 tests on in-memory SQLite; does not touch Neon)
cd backend
source .venv/bin/activate
pytest

# Frontend TypeScript check & production build
cd ../frontend
npm run build
```
