"""Pydantic models shared across the API surface."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field, PositiveInt, field_validator


class SessionSummary(BaseModel):
    code: str
    exam_name: str
    expires_at: datetime
    max_candidates: Optional[int] = None


class AuthSessionRequest(BaseModel):
    session_code: str = Field(min_length=5, max_length=5)
    candidate_id: str = Field(min_length=1, max_length=128)
    device_fingerprint: str = Field(min_length=8, max_length=255)
    agent_version: str = Field(min_length=1, max_length=32)

    @field_validator("session_code", mode="before")
    @classmethod
    def normalize_code(cls, value: str) -> str:
        if value is None:
            return value
        return value.upper()


class AuthSessionResponse(BaseModel):
    access_token: str
    expires_at: datetime
    session: SessionSummary
    hmac_secret: str
    poll_interval_seconds: int


class TeacherSessionCreateRequest(BaseModel):
    exam_name: str = Field(min_length=3, max_length=140)
    expires_at: datetime
    max_candidates: Optional[PositiveInt] = None


class TeacherSessionResponse(BaseModel):
    code: str
    expires_at: datetime
    max_candidates: Optional[int] = None
    created_at: datetime
    is_active: bool


class TeacherSessionListItem(BaseModel):
    code: str
    exam_name: str
    expires_at: datetime
    max_candidates: Optional[int] = None
    created_at: datetime
    is_active: bool


class TeacherSessionListResponse(BaseModel):
    sessions: List[TeacherSessionListItem]


class PurgeSessionsResponse(BaseModel):
    purged: int


class CaptureMetadata(BaseModel):
    captured_at: datetime
    session_code: str
    sequence: int = Field(ge=0)
    active_window: Optional[str] = None
    active_url: Optional[str] = None
    recent_urls: List[str] = Field(default_factory=list)


class TelemetryPayload(BaseModel):
    cpu_percent: float = Field(ge=0)
    memory_percent: float = Field(ge=0)
    process_list: List[str] = Field(default_factory=list)
    window_switches: int = Field(ge=0)
    restricted_actions: List[str] = Field(default_factory=list)


class ActionsPayload(BaseModel):
    events: List[Dict[str, Any]] = Field(default_factory=list)


class CaptureScreen(BaseModel):
    url: str
    monitor: int
    resolution: str
    dpi: int


class CaptureRecord(BaseModel):
    capture_id: str
    candidate_id: str
    captured_at: datetime
    screens: List[CaptureScreen]
    active_window: Optional[str]
    active_url: Optional[str]
    anomaly_score: float


class Pagination(BaseModel):
    page: int
    page_size: int
    total_pages: int


class SessionCapturesResponse(BaseModel):
    session: SessionSummary
    captures: List[CaptureRecord]
    pagination: Pagination


class CaptureAcceptedResponse(BaseModel):
    capture_id: str
    received_at: datetime
    next_allowed_upload: datetime
