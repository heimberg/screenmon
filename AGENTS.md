# Repository Guidelines

## Project Structure & Module Organization
- `apps/frontend`: Django-based UI for teacher login, session-code issuance, proctor consoles, candidate status boards, and capture review (templates in `templates/`, static assets in `static/`).
- `apps/backend`: FastAPI service exposing REST endpoints for telemetry uploads/auth, handling scheduling, websocket relays, and policy enforcement; background tasks live in `services/`.
- `clients/windows`: WPF/.NET agent capturing multi-DPI screenshots across all active monitors, posting telemetry to the backend, and taking randomized captures every 5–60 seconds while staying hidden in the system tray.
- `db/migrations`: Alembic migrations plus seed fixtures; Render runs them automatically on release.
- `infra`: Dockerfiles, `docker-compose.dev.yml`, and Render deploy specs for frontend/backend containers.
- `tests`: Pytest suites (unit + integration) plus Playwright-style API probes under `tests/e2e`.

## Build, Test, and Development Commands
- `poetry install` (run in `apps/frontend` or `apps/backend`) installs locked Python deps and tooling.
- Copy `apps/frontend/.env.example` to `.env` and tweak secrets before running any Django command.
- `poetry run python manage.py runserver 0.0.0.0:8001` from `apps/frontend` serves the Django UI (teacher login, session code creation with custom expiry, capture review, EN/DE toggle).
- `poetry run python manage.py purge_sessions` trims expired/old session metadata (30-day default) and should run in cron.
- `poetry run python manage.py seed_demo` provisions a demo teacher, session, students, and captures for UI walkthroughs.
- `poetry run django-admin compilemessages` refreshes localization catalogs whenever text changes.
- `poetry run uvicorn main:app --reload --host 0.0.0.0 --port 8000` from `apps/backend` starts FastAPI with hot reload; REST routes mount under `/api/v1`.
- `poetry run python manage.py test teachers` ensures Django-side integrations (forms, capture review, AI scaffolding) stay green.
- `docker compose -f infra/docker-compose.dev.yml up frontend backend db`: spins both services plus Postgres for parity with Render deployments.
- `dotnet build clients/windows/ScreenMon.Agent.csproj`: compiles the Windows collector.

## API & Authentication Overview
- Backend issues short-lived client tokens via `/api/v1/auth/session` using teacher-generated five-character session codes (randomized, expiration chosen per exam); FastAPI Depends chains verify the session, candidate ID, and device fingerprint.
- Teachers authenticate through Django’s built-in auth (backed by the same Postgres DB); the session-management view generates random five-character codes, enforces expiration, and exposes revocation tools.
- Dashboard entries link to a capture review page (`/sessions/<pk>/`) that groups telemetry/screenshot metadata by student and should be wired to backend REST feeds.
- Telemetry uploads hit `/api/v1/captures` (POST) with multipart payloads containing screenshots, telemetry JSON, and URL/action logs; responses include server receive timestamps for reconciliation.
- All endpoints require HTTPS (Render provides TLS); clients sign requests with HMAC headers derived from issued tokens to prevent replay.
- Teachers retrieve exam data through Django views backed by backend REST calls scoped to the provided session code; ensure role-based access before exposing captures.
- Capture review page groups submissions by student and displays placeholder AI summaries; once the backend LLM pipeline is ready, write results into `teachers_sessioninsight` via `teachers/services/insights.py`.

## AI Telemetry Pipeline (Planned)
- **Ingestion contract**: Backend must expose a `POST /api/v1/insights` (or batch job) that receives `(session_code, candidate_id)` and returns the raw capture bundle for LLM summarization. Ensure payload includes telemetry JSON, URL history, and screenshot references.
- **Scheduler**: Extend `teachers/services/insights.py` to enqueue InsightRequests to a worker (Celery or Render Cron). Each job should mark `SessionInsight.status` as `pending`, call the LLM, then update `summary` and `status`.
- **LLM invocation**: Create a backend microservice (FastAPI worker) that fetches captures from storage (S3, CDN) and calls the chosen LLM (e.g., OpenAI, Azure OpenAI). Log prompts/responses for audit; redact sensitive data before transmission.
- **Storage & retries**: Persist generated summaries in `teachers_sessioninsight.summary`; on errors, set status to `failed` and store stack trace for debugging. Expose a “Retry analysis” button in the UI that re-schedules the job.
- **Security**: Store API keys in Render environment variables; rotate regularly. Ensure screenshots/URLs meet privacy policies before sending to third parties.
- **UX integration**: When `SessionInsight.status == completed`, show the summary in the capture review page (already scaffolded). Add tooltips to indicate when the insight was generated and by which model.

## Coding Style & Naming Conventions
- Python uses Black (88 cols) + Ruff; format via `poetry run black .` and lint with `poetry run ruff check .`.
- Follow Pydantic models in `apps/backend/models.py`; request/response DTOs use `PascalCase` class names, snake_case fields.
- Django views live in `apps/frontend/views/` and follow `verb_noun` naming (e.g., `start_session`). Templates keep kebab-case names.
- Dockerfiles should stay minimal; PIN exact base images to avoid drift between Render deploys.

## Testing Guidelines
- Unit tests mirror module paths and end with `_test.py`; integration suites live under `tests/integration` and require Docker services running.
- Run `poetry run pytest` (frontend/backend) before commits; add `--cov=apps` to ensure ≥85% coverage for shared libraries.
- `poetry run python manage.py test teachers` validates Django-specific flows (forms, management commands, translations).
- End-to-end checks run via `poetry run pytest tests/e2e -m api` after `docker compose` is up.
- Windows agent tests execute with `dotnet test`; include randomized timer mocks to assert screenshot intervals (5–60s) and that the app minimizes to the system tray; mock backend endpoints using the FastAPI test client fixtures.

## Client Behavior & Anti-Cheating Rules
- Screenshot cadence is randomized per session and persisted so captures cannot be predicted; use secure PRNG seeds issued by the backend.
- The Windows agent must remain backgrounded (tray icon only) and block focus-stealing UI; log any attempt to terminate or elevate other apps.
- On first launch the client prompts the student for the teacher-supplied session code, validates it via `/api/v1/auth/session`, and binds all future uploads to that session.
- Session bindings store the teacher/exam association so uploaded captures resolve to the correct dashboard without manual tagging.
- Every capture batch bundles multi-monitor screen images (respecting native DPI), telemetry metrics (CPU spikes, focus changes), current/previous URLs, and recent shell/window actions; encrypt payloads before posting to `apps/backend`.
- Backend policies can quarantine a candidate by revoking auth tokens; ensure the client polls policy updates at least every 15 seconds.

## Commit & Pull Request Guidelines
- Commit subjects use imperative mood with optional scope prefix (`backend: add invigilator audit feed`).
- Keep schema changes + migrations in the same commit; document backward-incompatible changes in PR descriptions.
- PR checklist: describe behavior, list services touched, link tracking issues, attach screenshots/log excerpts for frontend or agent UX changes.
- Verify Docker images build locally (`docker build infra/backend`, `infra/frontend`) before requesting review; Render deploys read directly from these Dockerfiles.
