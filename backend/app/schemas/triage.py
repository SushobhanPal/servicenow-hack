from datetime import datetime
import uuid

from pydantic import BaseModel, Field, field_validator

from app.models.enums import ConcernCategory, UrgencyLevel
from app.schemas.common import ORMBase


class LLMContextMessage(BaseModel):
    sender_type: str
    content: str


class IntakeTurnInput(BaseModel):
    latest_message: str
    conversation_history: list[LLMContextMessage] = Field(default_factory=list)
    questions_asked_count: int = 0
    max_questions: int = 5
    force_summarize: bool = False
    available_department_codes: list[str] = Field(default_factory=list)


class IntakeTurnOutput(BaseModel):
    """Contract returned by the empathetic intake chatbot."""

    student_reply: str = Field(..., min_length=1)
    asked_followup_question: bool = False
    ready_for_triage: bool = False
    problem_summary: str | None = None


class WorkflowStepPlan(BaseModel):
    step_order: int = Field(..., ge=1)
    department_code: str = Field(..., min_length=2, max_length=64)
    title: str = Field(..., min_length=2, max_length=255)
    instructions: str = Field(..., min_length=2)

    @field_validator("department_code")
    @classmethod
    def normalize_step_dept_code(cls, value: str) -> str:
        return value.strip().upper()


class LLMAnalyzeInput(BaseModel):
    latest_message: str
    conversation_history: list[LLMContextMessage] = Field(default_factory=list)
    available_department_codes: list[str] = Field(default_factory=list)
    problem_summary: str | None = None


class LLMStructuredResponse(BaseModel):
    """Contract returned by the Triage & Workflow Agent LLM."""

    student_reply: str = Field(..., min_length=1)
    concern_category: ConcernCategory = ConcernCategory.OTHER
    urgency: UrgencyLevel = UrgencyLevel.LOW
    is_emergency: bool = False
    emergency_reason: str | None = None
    suggested_department_code: str = Field(..., min_length=2, max_length=64)
    involved_department_codes: list[str] = Field(default_factory=list)
    workflow_steps: list[WorkflowStepPlan] = Field(default_factory=list)
    recommendation_reason: str = Field(..., min_length=1)
    case_summary: str = Field(..., min_length=1)
    requires_human_review: bool = False
    recommended_next_steps: list[str] = Field(default_factory=list)

    @field_validator("suggested_department_code")
    @classmethod
    def normalize_dept_code(cls, value: str) -> str:
        return value.strip().upper()

    @field_validator("involved_department_codes")
    @classmethod
    def normalize_involved_codes(cls, value: list[str]) -> list[str]:
        seen: list[str] = []
        for item in value:
            code = item.strip().upper()
            if code and code not in seen:
                seen.append(code)
        return seen


class RecommendationItem(BaseModel):
    department_id: uuid.UUID
    department_code: str
    department_name: str
    service_name: str
    recommendation_reason: str
    eligibility_info: str
    estimated_waiting_time: str
    next_steps: list[str] = Field(default_factory=list)
    is_primary: bool = True


class TriageAnalyzeRequest(BaseModel):
    session_id: uuid.UUID
    concern_text: str | None = Field(
        default=None,
        min_length=1,
        max_length=5000,
        description="Optional updated concern text. If omitted, uses latest student message in the session.",
    )


class TriageAssessmentRead(ORMBase):
    id: uuid.UUID
    session_id: uuid.UUID
    student_id: uuid.UUID
    concern_text: str
    llm_provider: str
    is_fallback: bool
    student_reply: str
    concern_category: ConcernCategory
    urgency: UrgencyLevel
    is_emergency: bool = False
    emergency_reason: str | None = None
    suggested_department_id: uuid.UUID | None = None
    suggested_department_code: str
    involved_department_codes: list[str] = Field(default_factory=list)
    workflow_steps: list[WorkflowStepPlan] = Field(default_factory=list)
    recommendation_reason: str
    case_summary: str
    requires_human_review: bool
    recommended_next_steps: list[str] = Field(default_factory=list)
    recommendations: list[RecommendationItem] = Field(default_factory=list)
    created_at: datetime
