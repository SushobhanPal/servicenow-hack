import uuid
from typing import Any

from sqlalchemy import JSON, Boolean, Enum, ForeignKey, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.enums import ConcernCategory, UrgencyLevel
from app.models.mixins import TimestampMixin


class TriageAssessment(Base, TimestampMixin):
    __tablename__ = "triage_assessments"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    session_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("chat_sessions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    student_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    concern_text: Mapped[str] = mapped_column(Text, nullable=False)
    llm_provider: Mapped[str] = mapped_column(String(64), nullable=False)
    is_fallback: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    student_reply: Mapped[str] = mapped_column(Text, nullable=False)
    concern_category: Mapped[ConcernCategory] = mapped_column(
        Enum(ConcernCategory, native_enum=False, length=64),
        nullable=False,
        index=True,
    )
    urgency: Mapped[UrgencyLevel] = mapped_column(
        Enum(UrgencyLevel, native_enum=False, length=32),
        nullable=False,
        index=True,
    )
    is_emergency: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    emergency_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    suggested_department_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("departments.id", ondelete="SET NULL"),
        nullable=True,
    )
    suggested_department_code: Mapped[str] = mapped_column(String(64), nullable=False)
    involved_department_codes: Mapped[list[Any]] = mapped_column(JSON, nullable=False, default=list)
    workflow_plan_snapshot: Mapped[list[Any]] = mapped_column(JSON, nullable=False, default=list)
    recommendation_reason: Mapped[str] = mapped_column(Text, nullable=False)
    case_summary: Mapped[str] = mapped_column(Text, nullable=False)
    requires_human_review: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    recommended_next_steps: Mapped[list[Any]] = mapped_column(JSON, nullable=False, default=list)
    recommendations_snapshot: Mapped[list[Any]] = mapped_column(JSON, nullable=False, default=list)
    raw_llm_payload: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)

    session = relationship("ChatSession", back_populates="triage_assessments")
    suggested_department = relationship("Department")
