"""FastAPI dependency wiring for storage, settings, and auth."""

from __future__ import annotations

from typing import Annotated, Optional

from fastapi import Depends, Header, HTTPException, status

from .config import Settings, get_settings
from .rate_limiter import RateLimiter
from .security import TeacherPrincipal
from .storage import CandidateBinding, InMemoryStorage

_storage = InMemoryStorage()
_rate_limiter = RateLimiter()


def get_storage() -> InMemoryStorage:
    return _storage


def get_rate_limiter() -> RateLimiter:
    return _rate_limiter


def get_current_teacher(
    authorization: Annotated[Optional[str], Header(convert_underscores=False)] = None,
    settings: Settings = Depends(get_settings),
) -> TeacherPrincipal:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing teacher bearer token",
        )
    token = authorization.split(" ", 1)[1]
    if token != settings.teacher_api_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid teacher token"
        )
    return TeacherPrincipal(teacher_id="teacher-demo")


def get_client_binding(
    authorization: Annotated[Optional[str], Header(convert_underscores=False)] = None,
    storage: InMemoryStorage = Depends(get_storage),
) -> CandidateBinding:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing client bearer token",
        )
    token = authorization.split(" ", 1)[1]
    binding = storage.get_binding_by_token(token)
    if not binding:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Unknown client token"
        )
    return binding


def reset_state() -> None:
    """Reset singletons for test isolation."""

    global _storage, _rate_limiter
    _storage = InMemoryStorage()
    _rate_limiter = RateLimiter()
