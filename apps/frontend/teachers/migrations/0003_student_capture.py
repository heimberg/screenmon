from __future__ import annotations

import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("teachers", "0002_alter_sessioncode_max_candidates"),
    ]

    operations = [
        migrations.CreateModel(
            name="Student",
            fields=
                [
                    ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                    ("candidate_id", models.CharField(max_length=128, unique=True)),
                    ("display_name", models.CharField(max_length=255)),
                ],
            options={"ordering": ["display_name"]},
        ),
        migrations.CreateModel(
            name="Capture",
            fields=
                [
                    ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                    ("captured_at", models.DateTimeField()),
                    ("active_window", models.CharField(max_length=255)),
                    ("active_url", models.URLField(blank=True)),
                    ("anomaly_score", models.DecimalField(decimal_places=2, default=0, max_digits=5)),
                    ("screenshot_url", models.URLField(blank=True)),
                    ("telemetry", models.JSONField(blank=True, default=dict)),
                    ("session", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="captures", to="teachers.sessioncode")),
                    ("student", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="captures", to="teachers.student")),
                ],
            options={"ordering": ["-captured_at"]},
        ),
    ]
