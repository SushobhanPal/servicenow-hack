from collections.abc import Generator
from pathlib import Path
import sys

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.api.deps import get_agent_llm, get_chat_llm, get_llm
from app.core.database import Base, get_db
from app.core.security import hash_password
from app.integrations.llm.mock_provider import MockLLMProvider
from app.main import create_app
import app.models  # noqa: F401
from app.models.department import Department, DepartmentMembership
from app.models.enums import UserRole
from app.models.user import User
from scripts.seed_departments import seed_departments_and_rules


def _seed_isolated_test_users(db: Session) -> None:
    """Create isolated test-only accounts inside the in-memory SQLite Pytest DB."""
    test_accounts = [
        ("STU-1001", "alex.student@university.example.edu", "Alex Rivera", UserRole.STUDENT, []),
        ("STU-1002", "priya.student@university.example.edu", "Priya Patel", UserRole.STUDENT, []),
        ("STAFF-MH-01", "counsellor.mh@university.example.edu", "Dr. Maya Lin", UserRole.DEPARTMENT_STAFF, ["MENTAL_HEALTH"]),
        ("STAFF-AC-01", "advisor.academic@university.example.edu", "Jordan Brooks", UserRole.DEPARTMENT_STAFF, ["ACADEMIC_WELFARE"]),
        ("STAFF-FA-01", "officer.finance@university.example.edu", "Samira Hassan", UserRole.DEPARTMENT_STAFF, ["FINANCIAL_AID"]),
        ("STAFF-SW-01", "advisor.welfare@university.example.edu", "Liam O'Connor", UserRole.DEPARTMENT_STAFF, ["HOSTEL_ACCOMMODATION"]),
        ("STAFF-ACC-01", "specialist.access@university.example.edu", "Elena Novak", UserRole.DEPARTMENT_STAFF, ["INCLUSIVITY_SAFETY"]),
        ("ADMIN-01", "admin@university.example.edu", "Platform Administrator", UserRole.ADMIN, []),
    ]
    for uid, email, name, role, dept_codes in test_accounts:
        pwd = "AdminPassword123!" if role == UserRole.ADMIN else "DemoPassword123!"
        user = User(
            university_id=uid,
            email=email,
            full_name=name,
            password_hash=hash_password(pwd),
            role=role,
            is_active=True,
            auth_provider="local",
        )
        db.add(user)
        db.flush()
        for code in dept_codes:
            dept = db.scalar(select(Department).where(Department.code == code))
            if dept:
                db.add(
                    DepartmentMembership(
                        department_id=dept.id,
                        user_id=user.id,
                        title="Advisor",
                        is_lead=True,
                        is_active=True,
                    )
                )
    db.commit()


@pytest.fixture()
def db_session() -> Generator[Session, None, None]:
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(engine, "connect")
    def _set_sqlite_pragma(dbapi_connection, _connection_record) -> None:
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(bind=engine)
    TestingSessionLocal = sessionmaker(
        bind=engine,
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
    )

    with TestingSessionLocal() as session:
        seed_departments_and_rules(session)
        _seed_isolated_test_users(session)
        yield session

    Base.metadata.drop_all(bind=engine)
    engine.dispose()


@pytest.fixture()
def client(db_session: Session) -> Generator[TestClient, None, None]:
    app = create_app()

    def _override_get_db() -> Generator[Session, None, None]:
        yield db_session

    app.dependency_overrides[get_db] = _override_get_db
    app.dependency_overrides[get_llm] = lambda: MockLLMProvider()
    app.dependency_overrides[get_chat_llm] = lambda: MockLLMProvider()
    app.dependency_overrides[get_agent_llm] = lambda: MockLLMProvider()

    with TestClient(app) as test_client:
        yield test_client

    app.dependency_overrides.clear()


def login_and_get_headers(
    client: TestClient,
    identifier: str,
    password: str = "DemoPassword123!",
) -> dict[str, str]:
    response = client.post(
        "/api/v1/auth/login",
        json={"identifier": identifier, "password": password},
    )
    assert response.status_code == 200, response.text
    token = response.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}
