import uuid

from fastapi import APIRouter, Depends, Request, status
from sqlalchemy.orm import Session

from app.api.deps import get_agent_llm, require_roles
from app.core.database import get_db
from app.integrations.llm import BaseLLMProvider
from app.models.enums import UserRole
from app.models.user import User
from app.schemas.support_case import (
    SupportCaseCreateRequest,
    SupportCaseStudentDetail,
    SupportCaseStudentRead,
)
from app.services import case_service

router = APIRouter(tags=["Student Support Cases"])


@router.post(
    "/chat/sessions/{session_id}/support-cases",
    response_model=SupportCaseStudentDetail,
    status_code=status.HTTP_201_CREATED,
)
def submit_support_case(
    session_id: uuid.UUID,
    payload: SupportCaseCreateRequest,
    request: Request,
    student: User = Depends(require_roles(UserRole.STUDENT)),
    db: Session = Depends(get_db),
    agent_llm: BaseLLMProvider = Depends(get_agent_llm),
) -> SupportCaseStudentDetail:
    """
    Create ONE centralized Support Case from a chat session after explicit student confirmation.
    """
    ip_address = request.client.host if request.client else None
    return case_service.create_support_case(
        db,
        student=student,
        session_id=session_id,
        payload=payload,
        ip_address=ip_address,
        llm_provider=agent_llm,
    )


@router.get("/student/cases", response_model=list[SupportCaseStudentRead])
def list_my_cases(
    student: User = Depends(require_roles(UserRole.STUDENT)),
    db: Session = Depends(get_db),
) -> list[SupportCaseStudentRead]:
    """List all support cases owned by the authenticated student."""
    return case_service.list_student_cases(db, student_id=student.id)


@router.get("/student/cases/{case_reference}", response_model=SupportCaseStudentDetail)
def get_my_case_detail(
    case_reference: str,
    student: User = Depends(require_roles(UserRole.STUDENT)),
    db: Session = Depends(get_db),
) -> SupportCaseStudentDetail:
    """
    Track a specific support case owned by the authenticated student.
    Internal staff notes are excluded.
    """
    return case_service.get_student_case_detail(
        db,
        student=student,
        case_reference=case_reference,
    )
