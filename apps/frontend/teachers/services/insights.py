"""Placeholders for future AI-powered telemetry summaries."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

from django.utils import timezone

from teachers.models import Capture, SessionCode, SessionInsight, Student


@dataclass
class InsightRequest:
    session: SessionCode
    student: Student
    captures: Iterable[Capture]


class InsightScheduler:
    """Queues work for the future LLM summarizer."""

    def schedule(self, request: InsightRequest) -> SessionInsight:
        insight, _ = SessionInsight.objects.get_or_create(
            session=request.session,
            student=request.student,
            defaults={"status": SessionInsight.STATUS_PENDING},
        )
        insight.last_requested_at = timezone.now()
        insight.status = SessionInsight.STATUS_PENDING
        insight.save(update_fields=["last_requested_at", "status"])
        return insight
