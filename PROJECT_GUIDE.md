# Student Triage & Routing Platform (PS-1) — Project Understanding & Run Guide

## 1. What This Project Is

This is a full-stack **University Student Triage & Routing Platform** built for Problem Statement 1 (PS-1). Its core goal is to solve a common university support problem: **students shouldn't have to repeat their story to multiple departments**.

1. A student describes their concern once in an AI-assisted chat interface.
2. The backend analyzes the message (via a pluggable LLM provider) to classify the **concern category**, **urgency**, **summary**, and **human-review flag**, then matches it against database-driven **routing rules** and **department services**.
3. The student reviews the recommended department(s) and explicitly confirms submission, creating **one centralized Support Case** (`CASE-PS1-XXXXXX`).
4. Authorized department staff can view the case (including the student's chat context), assign it, post updates with strict visibility controls, and **share the same case** with other departments—without ever duplicating the ticket.

---

## 2. Tech Stack

| Layer | Technologies |
|---|---|
| **Frontend** | React 18, TypeScript, Vite 6, React Router v7, Axios, `lucide-react` |
| **Backend** | Python 3.11+, FastAPI, Pydantic v2 (`pydantic-settings`), Uvicorn |
| **Database & ORM** | Neon Serverless PostgreSQL, SQLAlchemy 2.x, Psycopg 3, Alembic |
| **Auth & Security** | Argon2 password hashing (`argon2-cffi`), HS256 JWT (`PyJWT`), token revocation table (`RevokedToken`), role- & department-scoped access control |
| **AI / Triage** | Pluggable `BaseLLMProvider` (`MockLLMProvider` for deterministic local dev, `HTTPExternalLLMProvider` for OpenAI-compatible endpoints) |
| **Testing** | Pytest (isolated in-memory SQLite test suite) + live Neon integration verification script |

---

## 3. High-Level Architecture

```mermaid
flowchart LR
    FE["React + TypeScript + Vite<br/>http://localhost:5173"] -->|"REST JSON + Bearer JWT"| API["FastAPI Backend<br/>http://localhost:8000/api/v1"]
    API -->|"SQLAlchemy 2.x + Psycopg 3"| DB[("Neon PostgreSQL<br/>(16 tables)")]
    API -->|"LLM_PROVIDER=mock | http"| LLM["LLM Triage Provider<br/>(Mock or OpenAI-compatible)"]
```

### Core Design Principles

- **Three Strict Roles (`UserRole` enum)**:
  - `STUDENT`: Can register publicly at `/signup`, chat, run triage, submit cases, and view their own cases + `STUDENT_VISIBLE` updates.
  - `DEPARTMENT_STAFF`: Created by an Admin. Can only access cases linked to their assigned department(s) or explicit case participation (`403 Forbidden` otherwise).
  - `ADMIN`: Manages departments, services, routing rules, staff accounts, user activation, and has cross-department case oversight.
- **Separated Login Portals**: `/login/student`, `/login/staff`, `/login/admin`. Logging in through the wrong portal is rejected by the backend with `403 Forbidden`.
- **Centralized Multi-Department Cases**:
  - Submitting a request creates **one** `SupportCase` with a non-guessable reference (`CASE-PS1-XXXXXX`).
  - Additional departments collaborate on the **same** case via `case_departments` (`CaseDepartmentLink`) and `case_participants` (`CaseParticipant`).
- **3-Tier Activity Visibility (`ActivityVisibility`)**:
  - `INTERNAL_DEPARTMENT`: Private to the authoring department (and Admin).
  - `SHARED_DEPARTMENTS`: Visible to all participating departments on the case (and Admin).
  - `STUDENT_VISIBLE`: Visible to the student, participating departments, and Admin.
- **Full Student Context for Staff**: Authorized staff viewing a case can see the student's chat sessions (`ChatSession` / `ChatMessage`) so the student never has to repeat their story.
- **Safe LLM Fallback**: `MockLLMProvider` (`LLM_PROVIDER=mock`) uses keyword-based deterministic triage for local development. `HTTPExternalLLMProvider` (`LLM_PROVIDER=http`) calls an external OpenAI-compatible endpoint and falls back safely with `requires_human_review=true` if unreachable.

---

## 4. Codebase Map

### Backend (`backend/`)

- `app/main.py` — FastAPI app factory, CORS, `RequestContextMiddleware`, exception handlers, `/health`, `/docs`.
- `app/core/`
  - `config.py` — Pydantic settings loaded from `backend/.env` (`DATABASE_URL`, `JWT_SECRET_KEY`, `LLM_PROVIDER`, `CORS_ORIGINS`, `SLA_OVERDUE_HOURS`, etc.).
  - `database.py` — SQLAlchemy engine/session setup.
  - `security.py` — Argon2 hashing & JWT creation/verification.
  - `exceptions.py` & `logging.py` — Structured error responses and logging.
- `app/models/` — 16 SQLAlchemy models + `enums.py`:
  - **Users & Auth**: `User`, `RevokedToken`
  - **Chat & Triage**: `ChatSession`, `ChatMessage`, `TriageAssessment`
  - **Departments & Routing**: `Department`, `DepartmentMembership`, `DepartmentService`, `RoutingRule`
  - **Cases**: `SupportCase`, `CaseDepartmentLink`, `CaseParticipant`, `CaseAssignment`, `CaseActivity`
  - **System**: `Notification`, `AuditLog`
- `app/api/v1/` — Route handlers mounted under `/api/v1`:
  - `auth.py`, `chat.py`, `triage.py`, `student_cases.py`, `department_cases.py`, `admin.py`, `notifications.py`
- `app/services/` — Business logic & transactional DB operations (`auth_service.py`, `chat_service.py`, `triage_service.py`, `recommendation_service.py`, `case_service.py`, `assignment_service.py`, `admin_service.py`, `notification_service.py`, `audit_service.py`).
- `app/integrations/llm/` — `base.py`, `factory.py`, `mock_provider.py`, `http_provider.py`.
- `migrations/` — Alembic schema migrations.
- `scripts/` — `seed_departments.py`, `init_accounts.py`, `seed_all.py`, `seed_demo_users.py`, `verify_neon_integration.py`.
- `tests/` — Isolated Pytest suite using in-memory SQLite (`conftest.py`).

### Frontend (`frontend/src/`)

- `App.tsx` — React Router setup with `ProtectedRoute` role guards.
- `context/AuthContext.tsx` — Stores JWT in `sessionStorage` (`ps1_access_token`) and validates session via `GET /auth/me`.
- `services/api.ts` — Axios instance (`VITE_API_BASE_URL`, default `http://localhost:8000/api/v1`) with Bearer token injection and 401 auto-logout.
- `services/` — `authService.ts`, `chatService.ts`, `triageService.ts`, `caseService.ts`, `departmentService.ts`, `adminService.ts`.
- `pages/`
  - `Login.tsx`, `SignUp.tsx`
  - `StudentDashboard.tsx`, `Chat.tsx`, `MyCases.tsx`
  - `DepartmentDashboard.tsx`, `CaseDetails.tsx`
  - `AdminDashboard.tsx`, `CoordinatorDashboard.tsx` (Admin all-cases view at `/admin/cases`)
- `components/` — `Navbar.tsx`, `Sidebar.tsx`, `ProtectedRoute.tsx`, `StatusBadge.tsx`, `Loading.tsx`, `ErrorMessage.tsx`.

---

## 5. Seeded Departments

`seed_departments.py` (and `seed_all.py`) initializes 5 university support departments and their routing rules:

| Code | Display Name |
|---|---|
| `MENTAL_HEALTH` | Mental Health & Counselling |
| `ACADEMIC_SUPPORT` | Academic Support |
| `FINANCIAL_AID` | Financial Aid & Assistance |
| `STUDENT_WELFARE` | Student Welfare & Personal Support |
| `ACCESSIBILITY` | Accessibility & Inclusion |

---

## 6. How to Run the Project Locally (Linux / macOS)

> **Prerequisites**: Python 3.11+, Node.js 18+, npm, and a PostgreSQL database URL (such as a free [Neon](https://neon.tech) PostgreSQL database, or a local PostgreSQL instance).

### Step 1: Configure & Start the Backend

Open **Terminal 1**:

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Edit `backend/.env` and set at minimum:
- `DATABASE_URL` — your PostgreSQL/Neon connection string (e.g. `postgresql+psycopg://user:pass@host/dbname?sslmode=require`)
- `JWT_SECRET_KEY` — any random string of at least 32 characters (you can generate one with `python3 -c "import secrets; print(secrets.token_urlsafe(48))"`)
- `LLM_PROVIDER=mock` (or `http` with `LLM_API_BASE_URL`, `LLM_API_KEY`, `LLM_MODEL` if using an external OpenAI-compatible LLM)

Run migrations and seed the database (skip if connecting to an already-migrated/seeded shared Neon database):

```bash
alembic upgrade head
python3 scripts/seed_all.py
```

> **Important**: `seed_all.py` (via `init_accounts.py`) prints the generated **Admin** and **Department Staff** login IDs, emails, and temporary passwords **once** in the terminal. Save them!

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
# Backend unit & API tests (uses in-memory SQLite; does not touch Neon)
cd backend
source .venv/bin/activate
pytest

# Frontend TypeScript check & production build
cd ../frontend
npm run build
```
