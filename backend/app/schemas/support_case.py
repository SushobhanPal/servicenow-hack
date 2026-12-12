from datetime import datetime
import uuid

from pydantic import BaseModel, Field

from app.models.enums import (
    ActivityUpdateType,
    ActivityVisibility,
    AssignmentStatus,
    CaseStatus,
    ConcernCategory,
    NotificationType,
    UrgencyLevel,
    WorkflowStepStatus,
)
from app.schemas.chat import ChatMessageRead
from app.schemas.common import ORMBase


class SupportCaseCreateRequest(BaseModel):
    confirm_submission: bool = Field(
        ...,
        description="Explicit student confirmation to submit the centralized support case.",
    )
    triage_assessment_id: uuid.UUID | None = None
    chosen_department_code: str | None = Field(
        default=None,
        max_length=64,
        description="Allows student to choose another recommended department.",
    )
    additional_notes: str | None = Field(default=None, max_length=3000)


class CaseDepartmentLinkRead(ORMBase):
    id: uuid.UUID
    department_id: uuid.UUID
    department_code: str
    department_name: str
    is_primary: bool
    reason: str | None = None
    created_at: datetime


class CaseParticipantRead(ORMBase):
    id: uuid.UUID
    user_id: uuid.UUID
    user_full_name: str
    user_email: str
    department_id: uuid.UUID
    department_code: str
    role_in_case: str
    can_view_full_concern: bool
    is_active: bool
    created_at: datetime


class CaseAssignmentRead(ORMBase):
    id: uuid.UUID
    department_id: uuid.UUID
    department_code: str
    assigned_to_user_id: uuid.UUID
    assigned_to_name: str
    assigned_by_user_id: uuid.UUID | None = None
    task_description: str | None = None
    status: AssignmentStatus
    assigned_at: datetime
    completed_at: datetime | None = None


class CaseActivityRead(ORMBase):
    id: uuid.UUID
    case_id: uuid.UUID
    department_id: uuid.UUID | None = None
    department_code: str | None = None
    staff_user_id: uuid.UUID | None = None
    staff_name: str | None = None
    update_type: ActivityUpdateType
    content: str
    visibility: ActivityVisibility
    previous_status: CaseStatus | None = None
    new_status: CaseStatus | None = None
    created_at: datetime


class CaseWorkflowStepRead(ORMBase):
    id: uuid.UUID
    case_id: uuid.UUID
    step_order: int
    department_id: uuid.UUID
    department_code: str
    department_name: str
    title: str
    instructions: str
    status: WorkflowStepStatus
    handoff_notes: str | None = None
    activated_at: datetime | None = None
    completed_at: datetime | None = None
    completed_by_user_id: uuid.UUID | None = None
    completed_by_name: str | None = None


class WorkflowCompleteStepRequest(BaseModel):
    handoff_notes: str | None = Field(default=None, max_length=3000)


class SupportCaseStudentRead(ORMBase):
    id: uuid.UUID
    case_reference: str
    chat_session_id: uuid.UUID | None = None
    concern_category: ConcernCategory
    urgency: UrgencyLevel
    is_emergency: bool = False
    emergency_reason: str | None = None
    primary_department_id: uuid.UUID
    primary_department_name: str
    primary_department_code: str
    status: CaseStatus
    current_step_order: int | None = None
    current_step_department_name: str | None = None
    total_workflow_steps: int = 0
    case_summary: str
    created_at: datetime
    updated_at: datetime


class SupportCaseStudentDetail(SupportCaseStudentRead):
    original_concern: str
    participating_departments: list[CaseDepartmentLinkRead] = Field(default_factory=list)
    workflow_steps: list[CaseWorkflowStepRead] = Field(default_factory=list)
    updates: list[CaseActivityRead] = Field(default_factory=list)


class SupportCaseStaffRead(ORMBase):
    id: uuid.UUID
    case_reference: str
    student_id: uuid.UUID
    student_university_id: str
    student_name: str
    chat_session_id: uuid.UUID | None = None
    original_concern: str
    case_summary: str
    concern_category: ConcernCategory
    urgency: UrgencyLevel
    is_emergency: bool = False
    emergency_reason: str | None = None
    primary_department_id: uuid.UUID
    primary_department_code: str
    primary_department_name: str
    recommended_department_id: uuid.UUID | None = None
    assigned_staff_id: uuid.UUID | None = None
    assigned_professional_name: str | None = None
    status: CaseStatus
    current_step_order: int | None = None
    current_step_department_code: str | None = None
    current_step_department_name: str | None = None
    total_workflow_steps: int = 0
    my_department_step_status: str | None = None
    requires_human_review: bool
    is_overdue: bool = False
    due_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class CaseStudentChatSessionRead(ORMBase):
    id: uuid.UUID
    title: str | None = None
    status: str
    latest_concern_summary: str | None = None
    is_originating_session: bool = False
    created_at: datetime
    updated_at: datetime
    messages: list[ChatMessageRead] = Field(default_factory=list)


class SupportCaseStaffDetail(SupportCaseStaffRead):
    conversation_context: str | None = None
    student_chat_sessions: list[CaseStudentChatSessionRead] = Field(default_factory=list)
    participating_departments: list[CaseDepartmentLinkRead] = Field(default_factory=list)
    participants: list[CaseParticipantRead] = Field(default_factory=list)
    assignments: list[CaseAssignmentRead] = Field(default_factory=list)
    activities: list[CaseActivityRead] = Field(default_factory=list)
    workflow_steps: list[CaseWorkflowStepRead] = Field(default_factory=list)


class CaseAssignRequest(BaseModel):
    staff_user_id: uuid.UUID
    department_id: uuid.UUID | None = None
    task_description: str | None = Field(default=None, max_length=1000)


class CaseUpdateNoteRequest(BaseModel):
    content: str = Field(..., min_length=1, max_length=5000)
    visibility: ActivityVisibility = ActivityVisibility.SHARED_DEPARTMENTS


class CaseStatusUpdateRequest(BaseModel):
    status: CaseStatus
    note: str | None = Field(default=None, max_length=2000)
    visibility: ActivityVisibility = ActivityVisibility.STUDENT_VISIBLE


class CaseAddParticipantRequest(BaseModel):
    department_code: str | None = Field(default=None, max_length=64)
    department_id: uuid.UUID | None = None
    staff_user_id: uuid.UUID | None = None
    role_in_case: str = Field(default="COLLABORATOR", max_length=64)
    can_view_full_concern: bool = True
    reason: str = Field(..., min_length=3, max_length=1000)


class NotificationRead(ORMBase):
    id: uuid.UUID
    recipient_user_id: uuid.UUID
    case_id: uuid.UUID | None = None
    notification_type: NotificationType
    title: str
    message: str
    is_read: bool
    created_at: datetime


class AdminReportSummary(BaseModel):
    total_cases: int
    cases_by_status: dict[str, int]
    cases_by_urgency: dict[str, int]
    cases_by_primary_department: dict[str, int]
    overdue_cases: int
    multi_department_cases: int
