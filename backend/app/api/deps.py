from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timezone
import uuid

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
import jwt
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.exceptions import AuthenticationError, PermissionDeniedError
from app.core.security import decode_access_token
from app.integrations.llm import (
    BaseLLMProvider,
    get_agent_llm_provider,
    get_chat_llm_provider,
    get_llm_provider,
)
from app.models.enums import UserRole
from app.models.user import User
from app.services.auth_service import is_token_revoked

_bearer_scheme = HTTPBearer(auto_error=False)


@dataclass(frozen=True)
class TokenContext:
    user: User
    jti: str
    expires_at: datetime


def get_token_context(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
    db: Session = Depends(get_db),
) -> TokenContext:
    """Validate Bearer JWT token, check revocation, and load active user."""
    if not credentials or credentials.scheme.lower() != "bearer":
        raise AuthenticationError("Authentication credentials were not provided.")

    try:
        payload = decode_access_token(credentials.credentials)
        user_id = uuid.UUID(str(payload["sub"]))
        jti = str(payload["jti"])
        exp_ts = int(payload["exp"])
    except (jwt.PyJWTError, ValueError, KeyError, TypeError) as exc:
        raise AuthenticationError("Invalid or expired authentication token.") from exc

    if is_token_revoked(db, jti):
        raise AuthenticationError("Authentication token has been revoked.")

    user = db.scalar(select(User).where(User.id == user_id))
    if not user or not user.is_active:
        raise AuthenticationError("User account is inactive or no longer exists.")

    return TokenContext(
        user=user,
        jti=jti,
        expires_at=datetime.fromtimestamp(exp_ts, tz=timezone.utc),
    )


def get_current_user(ctx: TokenContext = Depends(get_token_context)) -> User:
    return ctx.user


def require_roles(*allowed_roles: UserRole) -> Callable[[User], User]:
    """Dependency factory enforcing role-based access control."""

    def _checker(current_user: User = Depends(get_current_user)) -> User:
        if current_user.role not in allowed_roles:
            raise PermissionDeniedError("You do not have permission for this resource.")
        return current_user

    return _checker


def get_llm() -> BaseLLMProvider:
    return get_llm_provider()


def get_chat_llm() -> BaseLLMProvider:
    return get_chat_llm_provider()


def get_agent_llm() -> BaseLLMProvider:
    return get_agent_llm_provider()
