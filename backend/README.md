# Student Triage & Routing Platform (PS-1) — Backend API

FastAPI + PostgreSQL (Neon-ready) + SQLAlchemy 2.x + Alembic backend for the university Student Triage & Routing platform.

> **Scope**: Backend API only. Designed for separate React + TypeScript + Vite frontend integration via REST and OpenAPI (`/docs`).

---

## Architecture Highlights

- **Centralized Support Case Model**: Every confirmed student request creates **one** `SupportCase` with a unique non-guessable `case_reference` (`CASE-PS1-XXXXXX`). Multi-department collaboration uses `CaseDepartmentLink`, `CaseParticipant`, `CaseAssignment`, and `CaseActivity` on the same case—never duplicate cases per department.
- **Role-Based & Department-Level Access Control**:
  - Roles: `STUDENT`, `DEPARTMENT_STAFF`, `ADMIN`.
  - Knowing a `case_reference` alone never grants access.
  - `INTERNAL_DEPARTMENT` notes are isolated to the authoring department; `SHARED_DEPARTMENTS` updates coordinate across authorized participating departments; `STUDENT_VISIBLE` updates appear in the student's tracker.
- **Dual-LLM Intake & Workflow Layer**:
  - Abstract `BaseLLMProvider` interface in `app/integrations/llm/base.py`.
  - `CHAT_LLM_PROVIDER=groq` (empathetic 1–5 question intake + silent summary) and `AGENT_LLM_PROVIDER=openai` (emergency detection, involved departments, and sequential workflow steps) via `HTTPExternalLLMProvider`.
  - `MockLLMProvider` (`mock`) for deterministic offline development and testing, plus safe fallback (`is_fallback=true`, `requires_human_review=true`) when external APIs are unavailable.
- **Database-Driven Departments & Sequential Workflow**:
  - 10 seeded departments (`ACADEMIC_WELFARE`, `MENTAL_HEALTH`, `FINANCIAL_AID`, `GRIEVANCE_REDRESSAL`, `HEALTH_MEDICAL`, `HOSTEL_ACCOMMODATION`, `CAREER_PLACEMENT`, `WOMEN_GENDER_WELFARE`, `SPORTS_CULTURE`, `INCLUSIVITY_SAFETY`) plus `case_workflow_steps` handoff via `POST /api/v1/departments/me/cases/{case_reference}/workflow/complete-step`.

---

## Quick Start (Local Development)

### 1. Create `.env`

```powershell
cd backend
Copy-Item .env.example .env
```

Edit `.env` and set your Neon PostgreSQL `DATABASE_URL` and a strong `JWT_SECRET_KEY`:

```env
DATABASE_URL=postgresql+psycopg://<user>:<password>@<neon-host>/<dbname>?sslmode=require
JWT_SECRET_KEY=<at-least-32-random-characters>
LLM_PROVIDER=mock
```

### 2. Install Dependencies

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### 3. Run Database Migrations & Seed Data

```powershell
alembic upgrade head
python scripts/seed_all.py
```

### 4. Start the API Server

```powershell
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

- Swagger UI: `http://localhost:8000/docs`
- ReDoc: `http://localhost:8000/redoc`
- Health Check: `http://localhost:8000/health`

### 5. Run Tests

**Isolated Unit / API Tests (in-memory SQLite test harness — never modifies Neon data):**

```powershell
pytest
```

**Live Neon PostgreSQL Integration Verification:**

```powershell
python scripts/verify_neon_integration.py
```

Verifies Neon connectivity, Alembic schema (`alembic_version` + 16 application tables), transaction rollback, user CRUD & JWT authentication, chat/triage/support case/multi-department persistence, and cleans up synthetic test rows afterward.

> **Important**: `backend/.env` stores the active Neon pooled `DATABASE_URL` and is excluded from Git via `.gitignore`. Never commit `.env` or print credentials in logs.

---

## Docker Setup

Run API + local PostgreSQL via Docker Compose:

```powershell
cd backend
docker compose up --build
```

Then seed the database inside the running API container:

```powershell
docker compose exec api python scripts/seed_all.py
```

---

## Demo Accounts (Seeded by `scripts/seed_all.py`)

| Role | University ID | Email | Password | Department |
|---|---|---|---|---|
| `STUDENT` | `STU-1001` | `alex.student@university.example.edu` | `DemoPassword123!` | — |
| `STUDENT` | `STU-1002` | `priya.student@university.example.edu` | `DemoPassword123!` | — |
| `DEPARTMENT_STAFF` | `STAFF-MH-01` | `counsellor.mh@university.example.edu` | `DemoPassword123!` | `MENTAL_HEALTH` |
| `DEPARTMENT_STAFF` | `STAFF-AC-01` | `advisor.academic@university.example.edu` | `DemoPassword123!` | `ACADEMIC_SUPPORT` |
| `DEPARTMENT_STAFF` | `STAFF-FA-01` | `officer.finance@university.example.edu` | `DemoPassword123!` | `FINANCIAL_AID` |
| `DEPARTMENT_STAFF` | `STAFF-SW-01` | `advisor.welfare@university.example.edu` | `DemoPassword123!` | `STUDENT_WELFARE` |
| `DEPARTMENT_STAFF` | `STAFF-ACC-01` | `specialist.access@university.example.edu` | `DemoPassword123!` | `ACCESSIBILITY` |
| `COORDINATOR` | `COORD-01` | `coordinator@university.example.edu` | `DemoPassword123!` | `STUDENT_WELFARE` |
| `ADMIN` | `ADMIN-01` | `admin@university.example.edu` | `AdminPassword123!` | — |
