from __future__ import annotations

from django.contrib import admin

from .models import Capture, SessionCode, SessionInsight, Student


@admin.register(SessionCode)
class SessionCodeAdmin(admin.ModelAdmin):
    list_display = ("code", "exam_name", "created_by", "expires_at", "revoked_at", "created_at")
    search_fields = ("code", "exam_name", "created_by__email")
    list_filter = ("created_by", "expires_at")


@admin.register(Student)
class StudentAdmin(admin.ModelAdmin):
    list_display = ("display_name", "candidate_id")
    search_fields = ("display_name", "candidate_id")


@admin.register(Capture)
class CaptureAdmin(admin.ModelAdmin):
    list_display = ("session", "student", "captured_at", "anomaly_score")
    list_filter = ("session", "student")


@admin.register(SessionInsight)
class SessionInsightAdmin(admin.ModelAdmin):
    list_display = ("session", "student", "status", "last_requested_at")
    list_filter = ("status",)
