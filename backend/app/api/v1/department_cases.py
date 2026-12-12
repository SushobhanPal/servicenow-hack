from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.core.database import get_db
from app.models.enums import CaseStatus, UrgencyLevel, UserRole
from app.models.user import User
from app.schemas.department import DepartmentRead
from app.schemas.support_case import (
    CaseActivityRead,
    CaseAddParticipantRequest,
    CaseAssignRequest,
    CaseStatusUpdateRequest,
    CaseUpdateNoteRequest,
    SupportCaseStaffDetail,
    SupportCaseStaffRead,
    WorkflowCompleteStepRequest,
)
from app.services import admin_service, assignment_service, case_service

router = APIRouter(prefix="/departments", tags=["Department Dashboards & Case Collaboration"])

_STAFF_ROLES = (UserRole.DEPARTMENT_STAFF, UserRole.ADMIN)


@router.get("", response_model=list[DepartmentRead])
def list_active_departments(
    _current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[DepartmentRead]:
    """List active university support departments and their available services."""
    depts = admin_service.list_departments(db, include_inactive=False)
    return [DepartmentRead.model_validate(d) for d in depts]


@router.get("/me/cases", response_model=list[SupportCaseStaffRead])
def list_my_department_cases(
    status: CaseStatus | None = Query(default=None),
    urgency: UrgencyLevel | None = Query(default=None),
    department_code: str | None = Query(default=None),
    overdue_only: bool = Query(default=False),
    emergency_only: bool = Query(default=False),
    user: User = Depends(require_roles(*_STAFF_ROLES)),
    db: Session = Depends(get_db),
) -> list[SupportCaseStaffRead]:
    """List cases belonging to the staff member's authorized departments (emergencies prioritized first)."""
    return case_service.list_department_cases(
        db,
        user=user,
        status_filter=status,
        urgency_filter=urgency,
        department_code=department_code,
        overdue_only=overdue_only,
        emergency_only=emergency_only,
    )


@router.get("/{department_code}/cases", response_model=list[SupportCaseStaffRead])
def list_department_dashboard_cases(
    department_code: str,
    status: CaseStatus | None = Query(default=None),
    urgency: UrgencyLevel | None = Query(default=None),
    overdue_only: bool = Query(default=False),
    emergency_only: bool = Query(default=False),
    user: User = Depends(require_roles(*_STAFF_ROLES)),
    db: Session = Depends(get_db),
) -> list[SupportCaseStaffRead]:
    """
    Department-specific dashboard endpoint for any configured department code.
    """
    return case_service.list_department_cases(
        db,
        user=user,
        status_filter=status,
        urgency_filter=urgency,
        department_code=department_code,
        overdue_only=overdue_only,
        emergency_only=emergency_only,
    )


@router.get("/me/cases/{case_reference}", response_model=SupportCaseStaffDetail)
def get_case_detail(
    case_reference: str,
    user: User = Depends(require_roles(*_STAFF_ROLES)),
    db: Session = Depends(get_db),
) -> SupportCaseStaffDetail:
    """View centralized case details, context, participants, and permitted activity history."""
    return case_service.get_department_case_detail(
        db,
        user=user,
        case_reference=case_reference,
    )


@router.post("/me/cases/{case_reference}/assign", response_model=SupportCaseStaffDetail)
def assign_case(
    case_reference: str,
    payload: CaseAssignRequest,
    request: Request,
    user: User = Depends(require_roles(*_STAFF_ROLES)),
    db: Session = Depends(get_db),
) -> SupportCaseStaffDetail:
    """Assign a support case to an authorized staff member."""
    ip_address = request.client.host if request.client else None
    return assignment_service.assign_case_to_staff(
        db,
        actor=user,
        case_reference=case_reference,
        payload=payload,
        ip_address=ip_address,
    )


@router.post("/me/cases/{case_reference}/updates", response_model=CaseActivityRead)
def add_case_update(
    case_reference: str,
    payload: CaseUpdateNoteRequest,
    request: Request,
    user: User = Depends(require_roles(*_STAFF_ROLES)),
    db: Session = Depends(get_db),
) -> CaseActivityRead:
    """Add an internal, cross-department, or student-visible update to a centralized case."""
    ip_address = request.client.host if request.client else None
    return case_service.add_case_update(
        db,
        user=user,
        case_reference=case_reference,
        payload=payload,
        ip_address=ip_address,
    )


@router.patch("/me/cases/{case_reference}/status", response_model=SupportCaseStaffDetail)
def update_case_status(
    case_reference: str,
    payload: CaseStatusUpdateRequest,
    request: Request,
    user: User = Depends(require_roles(*_STAFF_ROLES)),
    db: Session = Depends(get_db),
) -> SupportCaseStaffDetail:
    """Transition a case's workflow status and record the transition history."""
    ip_address = request.client.host if request.client else None
    return case_service.update_case_status(
        db,
        user=user,
        case_reference=case_reference,
        payload=payload,
        ip_address=ip_address,
    )


@router.post("/me/cases/{case_reference}/participants", response_model=SupportCaseStaffDetail)
def add_case_participant(
    case_reference: str,
    payload: CaseAddParticipantRequest,
    request: Request,
    user: User = Depends(require_roles(*_STAFF_ROLES)),
    db: Session = Depends(get_db),
) -> SupportCaseStaffDetail:
    """
    Grant another authorized department and/or staff member access to the SAME centralized case.
    """
    ip_address = request.client.host if request.client else None
    return case_service.add_case_participant_or_department(
        db,
        user=user,
        case_reference=case_reference,
        payload=payload,
        ip_address=ip_address,
    )


@router.post("/me/cases/{case_reference}/workflow/complete-step", response_model=SupportCaseStaffDetail)
def complete_workflow_step(
    case_reference: str,
    payload: WorkflowCompleteStepRequest,
    request: Request,
    user: User = Depends(require_roles(*_STAFF_ROLES)),
    db: Session = Depends(get_db),
) -> SupportCaseStaffDetail:
    """
    Complete the currently active workflow step for this case and hand off to the next department.
    """
    ip_address = request.client.host if request.client else None
    return case_service.complete_workflow_step(
        db,
        user=user,
        case_reference=case_reference,
        payload=payload,
        ip_address=ip_address,
    )
