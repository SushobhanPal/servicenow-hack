from datetime import datetime
import uuid

from sqlalchemy import (
    Boolean,
    DateTime,
    Enum,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.enums import (
    AssignmentStatus,
    CaseStatus,
    ConcernCategory,
    UrgencyLevel,
    WorkflowStepStatus,
)
from app.models.mixins import TimestampMixin, utcnow


class SupportCase(Base, TimestampMixin):
    __tablename__ = "support_cases"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    case_reference: Mapped[str] = mapped_column(String(32), unique=True, nullable=False, index=True)
    student_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    chat_session_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("chat_sessions.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    triage_assessment_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("triage_assessments.id", ondelete="SET NULL"),
        nullable=True,
    )
    original_concern: Mapped[str] = mapped_column(Text, nullable=False)
    conversation_context: Mapped[str | None] = mapped_column(Text, nullable=True)
    case_summary: Mapped[str] = mapped_column(Text, nullable=False)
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
    primary_department_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("departments.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    recommended_department_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("departments.id", ondelete="SET NULL"),
        nullable=True,
    )
    assigned_staff_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    status: Mapped[CaseStatus] = mapped_column(
        Enum(CaseStatus, native_enum=False, length=32),
        nullable=False,
        default=CaseStatus.NEW,
        index=True,
    )
    is_emergency: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    emergency_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    current_step_order: Mapped[int | None] = mapped_column(Integer, nullable=True)
    requires_human_review: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    student_confirmed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utcnow,
        nullable=False,
    )
    due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    student = relationship("User", foreign_keys=[student_id])
    assigned_staff = relationship("User", foreign_keys=[assigned_staff_id])
    chat_session = relationship("ChatSession", back_populates="support_cases")
    triage_assessment = relationship("TriageAssessment")
    primary_department = relationship("Department", foreign_keys=[primary_department_id])
    recommended_department = relationship("Department", foreign_keys=[recommended_department_id])
    department_links = relationship(
        "CaseDepartmentLink",
        back_populates="support_case",
        cascade="all, delete-orphan",
    )
    participants = relationship(
        "CaseParticipant",
        back_populates="support_case",
        cascade="all, delete-orphan",
    )
    assignments = relationship(
        "CaseAssignment",
        back_populates="support_case",
        cascade="all, delete-orphan",
        order_by="CaseAssignment.assigned_at.desc()",
    )
    activities = relationship(
        "CaseActivity",
        back_populates="support_case",
        cascade="all, delete-orphan",
        order_by="CaseActivity.created_at.asc()",
    )
    workflow_steps = relationship(
        "CaseWorkflowStep",
        back_populates="support_case",
        cascade="all, delete-orphan",
        order_by="CaseWorkflowStep.step_order.asc()",
    )


class CaseDepartmentLink(Base, TimestampMixin):
    __tablename__ = "case_departments"
    __table_args__ = (
        UniqueConstraint("case_id", "department_id", name="uq_case_department"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    case_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("support_cases.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    department_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("departments.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    is_primary: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    added_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)

    support_case = relationship("SupportCase", back_populates="department_links")
    department = relationship("Department")
    added_by = relationship("User")


class CaseParticipant(Base, TimestampMixin):
    __tablename__ = "case_participants"
    __table_args__ = (
        UniqueConstraint("case_id", "user_id", name="uq_case_participant_user"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    case_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("support_cases.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    department_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("departments.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    role_in_case: Mapped[str] = mapped_column(String(64), default="COLLABORATOR", nullable=False)
    added_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    can_view_full_concern: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    support_case = relationship("SupportCase", back_populates="participants")
    user = relationship("User", foreign_keys=[user_id])
    department = relationship("Department")
    added_by = relationship("User", foreign_keys=[added_by_user_id])


class CaseAssignment(Base, TimestampMixin):
    __tablename__ = "case_assignments"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    case_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("support_cases.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    department_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("departments.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    assigned_to_user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    assigned_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    task_description: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[AssignmentStatus] = mapped_column(
        Enum(AssignmentStatus, native_enum=False, length=32),
        default=AssignmentStatus.ACTIVE,
        nullable=False,
    )
    assigned_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utcnow,
        nullable=False,
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    support_case = relationship("SupportCase", back_populates="assignments")
    department = relationship("Department")
    assigned_to = relationship("User", foreign_keys=[assigned_to_user_id])
    assigned_by = relationship("User", foreign_keys=[assigned_by_user_id])


class CaseWorkflowStep(Base, TimestampMixin):
    __tablename__ = "case_workflow_steps"
    __table_args__ = (
        UniqueConstraint("case_id", "step_order", name="uq_case_workflow_step_order"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    case_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("support_cases.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    step_order: Mapped[int] = mapped_column(Integer, nullable=False)
    department_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("departments.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    instructions: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[WorkflowStepStatus] = mapped_column(
        Enum(WorkflowStepStatus, native_enum=False, length=32),
        default=WorkflowStepStatus.PENDING,
        nullable=False,
        index=True,
    )
    handoff_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    activated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )

    support_case = relationship("SupportCase", back_populates="workflow_steps")
    department = relationship("Department")
    completed_by_user = relationship("User", foreign_keys=[completed_by_user_id])
