# ScreenMon Backend

FastAPI implementation of the ScreenMon ingestion + teacher APIs described in `API_CONTRACT.md`. The current version uses in-memory storage so it is ideal for local development and contract validation.

## Setup

```bash
cd apps/backend
poetry install
```

Environment variables:

| Variable | Default | Purpose |
| --- | --- | --- |
| `TEACHER_API_TOKEN` | `teacher-demo-token` | Static token used by Django when calling teacher endpoints. |
| `CLIENT_TOKEN_TTL_MINUTES` | `90` | Candidate token lifetime. |
| `POLL_INTERVAL_SECONDS` | `15` | Agent poll cadence returned to clients. |

## Running locally

```bash
poetry run uvicorn screenmon_backend.main:app --reload --host 0.0.0.0 --port 8000
```

Teacher endpoints expect `Authorization: Bearer teacher-demo-token` by default. Update the env var if you need something different.

## Tests

```bash
poetry run pytest
```

The suite exercises the happy path (teacher session creation → auth → capture upload) plus basic error scenarios.
