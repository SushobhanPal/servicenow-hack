import uuid
from typing import Any

from sqlalchemy import JSON, Enum, ForeignKey, Integer, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.enums import IntakePhase, MessageSenderType
from app.models.mixins import TimestampMixin


class ChatSession(Base, TimestampMixin):
    __tablename__ = "chat_sessions"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    student_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    title: Mapped[str | None] = mapped_column(String(255), nullable=True)
    status: Mapped[str] = mapped_column(String(32), default="ACTIVE", nullable=False)
    intake_phase: Mapped[IntakePhase] = mapped_column(
        Enum(IntakePhase, native_enum=False, length=32),
        default=IntakePhase.GATHERING_INFO,
        nullable=False,
    )
    questions_asked_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    problem_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    latest_concern_summary: Mapped[str | None] = mapped_column(Text, nullable=True)

    student = relationship("User", back_populates="chat_sessions")
    messages = relationship(
        "ChatMessage",
        back_populates="session",
        cascade="all, delete-orphan",
        order_by="ChatMessage.created_at",
    )
    triage_assessments = relationship(
        "TriageAssessment",
        back_populates="session",
        cascade="all, delete-orphan",
        order_by="TriageAssessment.created_at.desc()",
    )
    support_cases = relationship("SupportCase", back_populates="chat_session")


class ChatMessage(Base, TimestampMixin):
    __tablename__ = "chat_messages"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    session_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("chat_sessions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    sender_type: Mapped[MessageSenderType] = mapped_column(
        Enum(MessageSenderType, native_enum=False, length=32),
        nullable=False,
    )
    content: Mapped[str] = mapped_column(Text, nullable=False)
    metadata_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)

    session = relationship("ChatSession", back_populates="messages")
