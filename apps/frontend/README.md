# ScreenMon Teacher UI

Django application that lets teachers authenticate, mint five-character session codes with selectable expiration, and review capture metadata.

## Local Setup
1. Install Poetry 1.7+.
2. Copy `.env.example` to `.env` and adjust secrets/DB URL.
3. Install dependencies:
   ```bash
   poetry install
   ```
4. Apply migrations:
   ```bash
   poetry run python manage.py migrate
   ```
5. Create a superuser for the admin portal (optional but useful):
   ```bash
   poetry run python manage.py createsuperuser
   ```
6. Run the server:
   ```bash
   poetry run python manage.py runserver 0.0.0.0:8001
   ```

## Tests
```bash
poetry run pytest
```

## Internationalization
- Toggle EN/DE via the header slider in the UI.
- Recompile message catalogs after editing translations:
  ```bash
  poetry run django-admin compilemessages
  ```

## Maintenance
- Revoke a live session from the dashboard table when an exam ends.
- Click a session name to inspect captures grouped per student once backend data exists (view lives at `/sessions/<pk>/`).
- AI insight scaffolding exists at `teachers/services/insights.py`; once telemetry summaries are ready, schedule work there and persist results via `SessionInsight`.
- Create demo data any time via:
  ```bash
  poetry run python manage.py seed_demo --email demo-teacher@example.com --password demo12345
  ```
- Enforce the 30-day retention policy by running:
  ```bash
  poetry run python manage.py purge_sessions
  ```

## Data Retention
Session metadata older than the `DATA_RETENTION_DAYS` environment variable (default 30) can be purged via future management commands; the setting powers UI hints and backend policies.
