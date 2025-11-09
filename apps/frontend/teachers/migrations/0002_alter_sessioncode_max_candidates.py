from __future__ import annotations

from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("teachers", "0001_initial"),
    ]

    operations = [
        migrations.AlterField(
            model_name="sessioncode",
            name="max_candidates",
            field=models.PositiveIntegerField(blank=True, null=True),
        ),
    ]
