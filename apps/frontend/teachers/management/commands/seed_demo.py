from __future__ import annotations

import random
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.utils import timezone

from teachers.models import Capture, SessionCode, Student

User = get_user_model()

WINDOWS = ["Chrome", "VS Code", "Terminal", "PowerPoint", "Slack"]
URLS = [
    "https://stackoverflow.com/questions/",
    "https://docs.python.org/3/",
    "https://github.com/",
    "https://university.example.edu/exam",
]


class Command(BaseCommand):
    help = "Seed demo teacher, session, students, and capture data."

    def add_arguments(self, parser):
        parser.add_argument("--email", default="demo-teacher@example.com")
        parser.add_argument("--password", default="demo12345")

    def handle(self, *args, **options):
        email = options["email"]
        password = options["password"]
        teacher, created = User.objects.get_or_create(
            email=email,
            defaults={"username": email, "is_staff": True, "is_superuser": True},
        )
        if created:
            teacher.set_password(password)
            teacher.save()
            self.stdout.write(self.style.SUCCESS(f"Created demo teacher {email}"))
        else:
            self.stdout.write(self.style.WARNING(f"Using existing teacher {email}"))

        session, _ = SessionCode.objects.get_or_create(
            exam_name="Demo Exam",
            created_by=teacher,
            defaults={"expires_at": timezone.now() + timedelta(hours=4)},
        )

        students = [
            Student.objects.get_or_create(candidate_id=f"stu-{i}", defaults={"display_name": name})[0]
            for i, name in enumerate(["Alice Müller", "Ben Schmidt", "Clara Neumann"], start=1)
        ]

        Capture.objects.filter(session=session).delete()

        for student in students:
            for offset in range(5):
                Capture.objects.create(
                    session=session,
                    student=student,
                    captured_at=timezone.now() - timedelta(minutes=offset * 5),
                    active_window=random.choice(WINDOWS),
                    active_url=random.choice(URLS),
                    anomaly_score=round(random.uniform(0, 1), 2),
                    screenshot_url="https://placehold.co/800x600",
                    telemetry={"cpu_percent": random.randint(10, 80)},
                )

        self.stdout.write(self.style.SUCCESS("Demo data ready. Login with provided credentials."))
