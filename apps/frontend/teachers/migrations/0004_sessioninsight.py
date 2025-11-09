from __future__ import annotations

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("teachers", "0003_student_capture"),
    ]

    operations = [
        migrations.CreateModel(
            name="SessionInsight",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("summary", models.TextField(blank=True)),
                ("status", models.CharField(choices=[("pending", "Pending"), ("completed", "Completed"), ("failed", "Failed")], default="pending", max_length=32)),
                ("last_requested_at", models.DateTimeField(auto_now=True)),
                ("session", models.ForeignKey(on_delete=models.deletion.CASCADE, related_name="insights", to="teachers.sessioncode")),
                ("student", models.ForeignKey(on_delete=models.deletion.CASCADE, related_name="insights", to="teachers.student")),
            ],
            options={"ordering": ["student__display_name"], "unique_together": {("session", "student")}},
        ),
    ]
