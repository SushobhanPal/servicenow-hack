import uuid

from fastapi import APIRouter, Depends, Request, status
from sqlalchemy.orm import Session

from app.api.deps import get_agent_llm, get_chat_llm, require_roles
from app.core.database import get_db
from app.integrations.llm import BaseLLMProvider
from app.models.enums import UserRole
from app.models.user import User
from app.schemas.chat import (
    ChatMessageCreate,
    ChatMessageExchangeResponse,
    ChatMessageRead,
    ChatSessionCreate,
    ChatSessionDetail,
    ChatSessionRead,
)
from app.schemas.common import MessageResponse
from app.services import chat_service

router = APIRouter(prefix="/chat", tags=["Chat Sessions"])


@router.post("/sessions", response_model=ChatSessionRead, status_code=status.HTTP_201_CREATED)
def create_session(
    payload: ChatSessionCreate,
    student: User = Depends(require_roles(UserRole.STUDENT)),
    db: Session = Depends(get_db),
) -> ChatSessionRead:
    """Create a new chat session for the authenticated student."""
    session = chat_service.create_chat_session(db, student=student, payload=payload)
    return ChatSessionRead.model_validate(session)


@router.get("/sessions", response_model=list[ChatSessionRead])
def list_sessions(
    student: User = Depends(require_roles(UserRole.STUDENT)),
    db: Session = Depends(get_db),
) -> list[ChatSessionRead]:
    """List the authenticated student's chat sessions."""
    sessions = chat_service.list_student_sessions(db, student_id=student.id)
    return [ChatSessionRead.model_validate(s) for s in sessions]


@router.get("/sessions/{session_id}", response_model=ChatSessionDetail)
def get_session(
    session_id: uuid.UUID,
    student: User = Depends(require_roles(UserRole.STUDENT)),
    db: Session = Depends(get_db),
) -> ChatSessionDetail:
    """Retrieve a specific chat session owned by the authenticated student."""
    return chat_service.get_student_session_detail(
        db,
        student_id=student.id,
        session_id=session_id,
    )


@router.post(
    "/sessions/{session_id}/messages",
    response_model=ChatMessageExchangeResponse,
    status_code=status.HTTP_201_CREATED,
)
def send_message(
    session_id: uuid.UUID,
    payload: ChatMessageCreate,
    student: User = Depends(require_roles(UserRole.STUDENT)),
    db: Session = Depends(get_db),
    chat_llm: BaseLLMProvider = Depends(get_chat_llm),
    agent_llm: BaseLLMProvider = Depends(get_agent_llm),
) -> ChatMessageExchangeResponse:
    """Store a student message, run empathetic intake (up to 5 questions), and auto-triage when ready."""
    return chat_service.post_message_and_get_assistant_reply(
        db,
        student_id=student.id,
        session_id=session_id,
        content=payload.content,
        llm_provider=chat_llm,
        agent_llm_provider=agent_llm,
    )


@router.get("/sessions/{session_id}/messages", response_model=list[ChatMessageRead])
def get_messages(
    session_id: uuid.UUID,
    student: User = Depends(require_roles(UserRole.STUDENT)),
    db: Session = Depends(get_db),
) -> list[ChatMessageRead]:
    """Retrieve message history for a chat session owned by the authenticated student."""
    messages = chat_service.list_session_messages(
        db,
        student_id=student.id,
        session_id=session_id,
    )
    return [ChatMessageRead.model_validate(m) for m in messages]


@router.delete("/sessions/{session_id}", response_model=MessageResponse)
def delete_session(
    session_id: uuid.UUID,
    request: Request,
    student: User = Depends(require_roles(UserRole.STUDENT)),
    db: Session = Depends(get_db),
) -> MessageResponse:
    """Delete a chat session owned by the authenticated student."""
    ip_address = request.client.host if request.client else None
    chat_service.delete_chat_session(
        db,
        student_id=student.id,
        session_id=session_id,
        ip_address=ip_address,
    )
    return MessageResponse(message="Chat session deleted.")
