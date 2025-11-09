from __future__ import annotations

from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core import management
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from .models import Capture, SessionCode, SessionInsight, Student


class DashboardViewTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user("teacher@example.com", "teacher@example.com", "pass12345")

    def test_dashboard_requires_login(self):
        response = self.client.get(reverse("teachers:dashboard"))
        self.assertEqual(response.status_code, 302)
        self.assertIn("/login/", response["Location"])

    def test_create_session_code(self):
        client = Client()
        client.force_login(self.user)
        payload = {
            "exam_name": "Midterm",
            "duration_days": 0,
            "duration_hours": 2,
            "duration_minutes": 0,
            "max_candidates": 20,
        }
        response = client.post(reverse("teachers:dashboard"), payload)
        self.assertEqual(response.status_code, 302)
        self.assertEqual(SessionCode.objects.count(), 1)

    def test_create_session_code_without_max_candidates(self):
        client = Client()
        client.force_login(self.user)
        payload = {
            "exam_name": "Oral Exam",
            "duration_days": 0,
            "duration_hours": 1,
            "duration_minutes": 30,
            "max_candidates": "",
        }
        response = client.post(reverse("teachers:dashboard"), payload)
        self.assertEqual(response.status_code, 302)
        session = SessionCode.objects.get()
        self.assertIsNone(session.max_candidates)

    def test_revoke_session(self):
        session = SessionCode.objects.create(
            exam_name="Midterm",
            expires_at=timezone.now() + timedelta(hours=2),
            created_by=self.user,
        )
        client = Client()
        client.force_login(self.user)
        response = client.post(reverse("teachers:revoke-session", args=[session.pk]))
        self.assertEqual(response.status_code, 302)
        session.refresh_from_db()
        self.assertIsNotNone(session.revoked_at)

    def test_purge_command(self):
        old_session = SessionCode.objects.create(
            exam_name="Old",
            expires_at=timezone.now() - timedelta(days=40),
            created_by=self.user,
        )
        old_session.created_at = timezone.now() - timedelta(days=40)
        old_session.save(update_fields=["created_at"])
        management.call_command("purge_sessions")
        self.assertFalse(SessionCode.objects.filter(pk=old_session.pk).exists())

    def test_session_detail_requires_ownership(self):
        session = SessionCode.objects.create(
            exam_name="Physics",
            expires_at=timezone.now() + timedelta(hours=2),
            created_by=self.user,
        )
        student = Student.objects.create(candidate_id="stu-1", display_name="Ada Lovelace")
        Capture.objects.create(
            session=session,
            student=student,
            captured_at=timezone.now(),
            active_window="VS Code",
            active_url="https://example.com",
            anomaly_score=0.9,
            screenshot_url="https://cdn.example/screen.png",
        )
        SessionInsight.objects.create(session=session, student=student, status=SessionInsight.STATUS_PENDING)
        client = Client()
        client.force_login(self.user)
        response = client.get(reverse("teachers:session-detail", args=[session.pk]))
        self.assertContains(response, "Ada Lovelace")
