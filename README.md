# Student Triage & Routing Platform (PS-1)

A full-stack university **Student Triage & Routing** platform built with **FastAPI**, **Neon Serverless PostgreSQL**, **SQLAlchemy 2.x**, **Alembic**, and **React + TypeScript + Vite**.

Students chat with an empathetic intake assistant (powered by **Groq**) that asks up to 5 clarifying questions, silently summarizes the concern, and sends it to a **Triage & Workflow Agent** (powered by **OpenAI**). The Agent flags emergencies (pushing them to the top of department queues), identifies all involved departments, and builds an ordered sequential workflow across them on **one centralized Support Case** (`CASE-PS1-XXXXXX`).

---

## Architecture Overview

```text
React + TypeScript + Vite (http://localhost:5173)
        │  REST / JSON + Bearer JWT
        ▼
FastAPI Backend (http://localhost:8000/api/v1)
        ├── CHAT_LLM_PROVIDER (Groq)   → Empathetic intake (1–5 questions + silent summary)
        ├── AGENT_LLM_PROVIDER (OpenAI) → Emergency check + Involved depts + Sequential workflow
        ▼
Neon Serverless PostgreSQL (17 tables)
```

- **Three Strict User Roles**: `STUDENT`, `DEPARTMENT_STAFF`, `ADMIN` (each with a dedicated login portal).
- **Empathetic Intake + 1-Message Quick Submit**: The chatbot asks 1–5 gentle clarifying questions (stopping early when clear), or the student can click **Confirm & Submit with Current Info** after just 1 message.
- **Emergency Queue Priority**: Cases flagged `is_emergency=true` receive an `EMERGENCY` badge, `HIGH` urgency, and are pinned to the top of department queues.
- **Sequential Multi-Department Workflow**: Every confirmed request creates **one** `SupportCase` (`CASE-PS1-XXXXXX`) with ordered `CaseWorkflowStep` steps. Only involved departments are linked and notified. Downstream departments see `Pending at [Current Dept]`, and completing Step 1 hands off to Step 2 automatically.
- **Strict Privacy & Visibility**: Students see their workflow progress and `STUDENT_VISIBLE` updates; `INTERNAL_DEPARTMENT` notes stay private; unrelated departments receive `403 Forbidden`.

---

## Project Structure

```text
servicenow-hack/
├── README.md                  # Quickstart & walkthrough (this file)
├── PROJECT_GUIDE.md           # Detailed project & run guide
├── backend/
│   ├── app/
│   │   ├── main.py            # FastAPI app, CORS, /health, Swagger /docs
│   │   ├── api/v1/            # auth, chat, triage, student_cases, department_cases, admin, notifications
│   │   ├── core/              # config (.env), database pooling, Argon2 & JWT security, exceptions
│   │   ├── integrations/llm/  # BaseLLMProvider, HTTPExternalLLMProvider (Groq/OpenAI), MockLLMProvider
│   │   ├── middleware/        # Request ID logging & safe JSON error handlers
│   │   ├── models/            # 17 SQLAlchemy 2.x tables + enums
│   │   ├── schemas/           # Pydantic v2 request/response contracts
│   │   └── services/          # Business logic, workflow handoff & atomic DB transactions
│   ├── migrations/            # Alembic schema migrations
│   ├── scripts/               # seed_departments.py, init_accounts.py, seed_all.py, verify_neon_integration.py
│   ├── tests/                 # 18 isolated Pytest tests
│   ├── ARCHITECTURE.md        # Full system & database architecture with Mermaid diagrams
│   └── requirements.txt
└── frontend/
    ├── src/
    │   ├── components/        # Navbar, Sidebar, ProtectedRoute, StatusBadge (Emergency & Workflow badges)
    │   ├── context/           # AuthContext (sessionStorage JWT + /auth/me verification)
    │   ├── pages/             # Login, SignUp, StudentDashboard, Chat, MyCases, CaseDetails,
    │   │                      # DepartmentDashboard, CoordinatorDashboard, AdminDashboard
    │   ├── services/          # Axios client + auth, chat, triage, case, department, admin services
    │   └── types/             # TypeScript interfaces matching FastAPI schemas
    └── package.json
```

---

## Prerequisites

- **Python** 3.11+
- **Node.js** 18+ and **npm**
- **Neon PostgreSQL** connection string (`DATABASE_URL`)
- **Groq API Key** and **OpenAI API Key** (optional for local dev—falls back to `mock` if omitted)

---

## Setup & Running Locally (Linux / macOS)

### 1. Backend (`backend/`)

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Edit `backend/.env` and set:
- `DATABASE_URL` — your Neon PostgreSQL connection string (`postgresql+psycopg://...` or `postgresql://...`)
- `JWT_SECRET_KEY` — any random string of at least 32 characters
- `CHAT_LLM_PROVIDER=groq`, `GROQ_API_KEY=...`, `GROQ_MODEL=llama-3.3-70b-versatile`
- `AGENT_LLM_PROVIDER=openai`, `OPENAI_API_KEY=...`, `OPENAI_MODEL=gpt-4o-mini`
  *(Set `CHAT_LLM_PROVIDER=openai` to use OpenAI for both.)*

Run migrations, seed the 10 departments, and initialize Admin/Staff accounts:

```bash
alembic upgrade head
python3 scripts/seed_departments.py
python3 scripts/init_accounts.py --with-staff
```

Start the FastAPI server:

```bash
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

- Health Check: `http://localhost:8000/health` (`{"status": "ok", "database": "ok"}`)
- Swagger API Docs: `http://localhost:8000/docs`

### 2. Frontend (`frontend/`)

Open a second terminal:

```bash
cd frontend
cp .env.example .env
npm install
npm run dev
```

Open `http://localhost:5173`:
- Student Sign Up: `/signup`
- Student Login: `/login/student`
- Department Staff Login: `/login/staff`
- Admin Login: `/login/admin`

---

## Seeded Support Departments (10)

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

## Running Tests & Verification

```bash
# Backend isolated unit & API tests (18 tests on in-memory SQLite; never modifies Neon)
cd backend && source .venv/bin/activate && pytest

# Frontend TypeScript check & production build
cd frontend && npm run build
```

---

## Additional Documentation

- [PROJECT_GUIDE.md](PROJECT_GUIDE.md) — Complete project walkthrough & troubleshooting
- [backend/ARCHITECTURE.md](backend/ARCHITECTURE.md) — Detailed system, workflow & database architecture with Mermaid diagrams
- [backend/README.md](backend/README.md) — Backend reference
- [frontend/README.md](frontend/README.md) — Frontend structure
