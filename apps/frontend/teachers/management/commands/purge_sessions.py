from __future__ import annotations

from django.core.management.base import BaseCommand

from teachers.models import SessionCode


class Command(BaseCommand):
    help = "Delete SessionCode rows older than DATA_RETENTION_DAYS."

    def handle(self, *args, **options):
        deleted = SessionCode.expire_stale()
        self.stdout.write(self.style.SUCCESS(f"Purged {deleted} expired session codes."))
