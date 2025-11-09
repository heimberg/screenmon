"""Runtime configuration helpers for the backend service."""

from __future__ import annotations

import os
from functools import lru_cache

from pydantic import BaseModel, Field


class Settings(BaseModel):
    """Application settings sourced from environment variables."""

    teacher_api_token: str = Field(
        default="teacher-demo-token",
        description="Static token used to simulate Django-issued JWTs.",
    )
    client_token_ttl_minutes: int = Field(
        default=90, description="How long candidate tokens remain valid."
    )
    poll_interval_seconds: int = Field(
        default=15, description="Default cadence for client polling."
    )
    auth_rate_per_minute: int = Field(
        default=30, description="Max /auth/session attempts per IP each minute."
    )
    capture_rate_per_minute: int = Field(
        default=10, description="Max capture uploads per client token each minute."
    )
    data_retention_days: int = Field(
        default=30, description="Retention window for sessions when purging."
    )


@lru_cache
def get_settings() -> Settings:
    """Load settings from environment variables once per process."""

    data = {}
    if value := os.getenv("TEACHER_API_TOKEN"):
        data["teacher_api_token"] = value
    if value := os.getenv("CLIENT_TOKEN_TTL_MINUTES"):
        data["client_token_ttl_minutes"] = int(value)
    if value := os.getenv("POLL_INTERVAL_SECONDS"):
        data["poll_interval_seconds"] = int(value)
    if value := os.getenv("AUTH_RATE_PER_MINUTE"):
        data["auth_rate_per_minute"] = int(value)
    if value := os.getenv("CAPTURE_RATE_PER_MINUTE"):
        data["capture_rate_per_minute"] = int(value)
    if value := os.getenv("DATA_RETENTION_DAYS"):
        data["data_retention_days"] = int(value)
    return Settings(**data)
