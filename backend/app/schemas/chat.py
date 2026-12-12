from datetime import datetime
from typing import Any
import uuid

from pydantic import BaseModel, Field

from app.models.enums import IntakePhase, MessageSenderType
from app.schemas.common import ORMBase
from app.schemas.triage import TriageAssessmentRead


class ChatSessionCreate(BaseModel):
    title: str | None = Field(default=None, max_length=255)


class ChatMessageCreate(BaseModel):
    content: str = Field(..., min_length=1, max_length=5000)


class ChatMessageRead(ORMBase):
    id: uuid.UUID
    session_id: uuid.UUID
    sender_type: MessageSenderType
    content: str
    metadata_json: dict[str, Any] | None = None
    created_at: datetime


class ChatSessionRead(ORMBase):
    id: uuid.UUID
    student_id: uuid.UUID
    title: str | None = None
    status: str
    intake_phase: IntakePhase = IntakePhase.GATHERING_INFO
    questions_asked_count: int = 0
    latest_concern_summary: str | None = None
    created_at: datetime
    updated_at: datetime


class ChatSessionDetail(ChatSessionRead):
    messages: list[ChatMessageRead] = Field(default_factory=list)
    linked_case_references: list[str] = Field(default_factory=list)
    latest_triage: TriageAssessmentRead | None = None


class ChatMessageExchangeResponse(BaseModel):
    student_message: ChatMessageRead
    assistant_message: ChatMessageRead | None = None
    llm_provider: str | None = None
    is_fallback: bool = False
    intake_phase: IntakePhase = IntakePhase.GATHERING_INFO
    questions_asked_count: int = 0
    ready_for_triage: bool = False
    latest_triage: TriageAssessmentRead | None = None
