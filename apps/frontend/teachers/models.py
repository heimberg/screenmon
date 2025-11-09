from __future__ import annotations

import secrets
import string
from datetime import timedelta

from decimal import Decimal

from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import models
from django.utils import timezone

User = get_user_model()


def generate_code(length: int = 5) -> str:
    alphabet = string.ascii_uppercase + string.digits
    return "".join(secrets.choice(alphabet) for _ in range(length))


class SessionCode(models.Model):
    code = models.CharField(max_length=5, unique=True, editable=False)
    exam_name = models.CharField(max_length=255)
    expires_at = models.DateTimeField()
    max_candidates = models.PositiveIntegerField(null=True, blank=True)
    created_by = models.ForeignKey(User, on_delete=models.CASCADE, related_name="session_codes")
    created_at = models.DateTimeField(auto_now_add=True)
    revoked_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]

    def save(self, *args, **kwargs):
        if not self.code:
            self.code = self._generate_unique_code()
        super().save(*args, **kwargs)

    def _generate_unique_code(self) -> str:
        for _ in range(10):
            candidate = generate_code()
            if not SessionCode.objects.filter(code=candidate).exists():
                return candidate
        raise RuntimeError("Unable to generate unique session code")

    @property
    def is_active(self) -> bool:
        return self.revoked_at is None and self.expires_at > timezone.now()

    def revoke(self) -> None:
        self.revoked_at = timezone.now()
        self.save(update_fields=["revoked_at"])

    @classmethod
    def expire_stale(cls) -> int:
        cutoff = timezone.now() - timedelta(days=settings.DATA_RETENTION_DAYS)
        qs = cls.objects.filter(created_at__lt=cutoff)
        count = qs.count()
        qs.delete()
        return count


class Student(models.Model):
    candidate_id = models.CharField(max_length=128, unique=True)
    display_name = models.CharField(max_length=255)

    class Meta:
        ordering = ["display_name"]

    def __str__(self) -> str:
        return self.display_name


class Capture(models.Model):
    session = models.ForeignKey(SessionCode, on_delete=models.CASCADE, related_name="captures")
    student = models.ForeignKey(Student, on_delete=models.CASCADE, related_name="captures")
    captured_at = models.DateTimeField()
    active_window = models.CharField(max_length=255)
    active_url = models.URLField(blank=True)
    anomaly_score = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    screenshot_url = models.URLField(blank=True)
    telemetry = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ["-captured_at"]

    @property
    def is_alert(self) -> bool:
        return Decimal(self.anomaly_score) >= Decimal("0.5")


class SessionInsight(models.Model):
    STATUS_PENDING = "pending"
    STATUS_COMPLETED = "completed"
    STATUS_FAILED = "failed"
    STATUS_CHOICES = [
        (STATUS_PENDING, "Pending"),
        (STATUS_COMPLETED, "Completed"),
        (STATUS_FAILED, "Failed"),
    ]

    session = models.ForeignKey(SessionCode, on_delete=models.CASCADE, related_name="insights")
    student = models.ForeignKey(Student, on_delete=models.CASCADE, related_name="insights")
    summary = models.TextareaField = models.TextField(blank=True)
    status = models.CharField(max_length=32, choices=STATUS_CHOICES, default=STATUS_PENDING)
    last_requested_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ("session", "student")
        ordering = ["student__display_name"]

    def __str__(self) -> str:
        return f"Insight {self.session.code} - {self.student.display_name}"
