"""FastAPI application implementing the ScreenMon backend contract."""

from __future__ import annotations

import json
import math
from datetime import datetime, timedelta, timezone
from typing import List, Optional

from fastapi import Depends, FastAPI, HTTPException, Request, Response, status
from fastapi.responses import JSONResponse
from fastapi.routing import APIRouter
from starlette.datastructures import UploadFile

from .config import Settings, get_settings
from .dependencies import (
    get_client_binding,
    get_current_teacher,
    get_rate_limiter,
    get_storage,
)
from .models import (
    AuthSessionRequest,
    AuthSessionResponse,
    CaptureAcceptedResponse,
    CaptureMetadata,
    CaptureRecord,
    CaptureScreen,
    Pagination,
    PurgeSessionsResponse,
    SessionCapturesResponse,
    SessionSummary,
    TeacherSessionCreateRequest,
    TeacherSessionListItem,
    TeacherSessionListResponse,
    TeacherSessionResponse,
    TelemetryPayload,
)
from .rate_limiter import RateLimitError, RateLimiter
from .security import TeacherPrincipal, compute_signature
from .storage import CandidateBinding, InMemoryStorage, ScreenUploadData, TeacherSession


api_router = APIRouter(prefix="/api/v1")
app = FastAPI(
    title="ScreenMon Backend",
    version="0.1.0",
    description="REST + telemetry ingestion service for ScreenMon agents.",
)


@app.get("/healthz")
def health() -> dict[str, str]:
    return {"status": "ok"}


@api_router.post(
    "/teacher/sessions",
    response_model=TeacherSessionResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_teacher_session(
    payload: TeacherSessionCreateRequest,
    teacher: TeacherPrincipal = Depends(get_current_teacher),
    storage: InMemoryStorage = Depends(get_storage),
) -> TeacherSessionResponse:
    try:
        session = storage.create_session(
            exam_name=payload.exam_name,
            expires_at=payload.expires_at,
            max_candidates=payload.max_candidates,
            teacher_id=teacher.teacher_id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    return _session_to_response(session)


@api_router.get(
    "/teacher/sessions",
    response_model=TeacherSessionListResponse,
)
def list_teacher_sessions(
    teacher: TeacherPrincipal = Depends(get_current_teacher),
    storage: InMemoryStorage = Depends(get_storage),
) -> TeacherSessionListResponse:
    sessions = storage.list_sessions(teacher.teacher_id)
    return TeacherSessionListResponse(
        sessions=[_session_to_list_item(session) for session in sessions]
    )


@api_router.get(
    "/teacher/sessions/{code}/captures",
    response_model=SessionCapturesResponse,
)
def list_session_captures(
    code: str,
    page: int = 1,
    page_size: int = 20,
    candidate_id: Optional[str] = None,
    teacher: TeacherPrincipal = Depends(get_current_teacher),
    storage: InMemoryStorage = Depends(get_storage),
) -> SessionCapturesResponse:
    try:
        session, captures, total = storage.list_captures(
            session_code=code, page=page, page_size=page_size, candidate_id=candidate_id
        )
    except LookupError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Session not found")
    except ValueError:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid pagination parameters")

    if session.owner_id != teacher.teacher_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Session not found")

    total_pages = math.ceil(total / page_size) if total else 0
    return SessionCapturesResponse(
        session=_session_to_summary(session),
        captures=[
            _to_capture_record(record)
            for record in captures
        ],
        pagination=Pagination(page=page, page_size=page_size, total_pages=total_pages),
    )


@api_router.delete("/teacher/sessions/{code}", status_code=status.HTTP_204_NO_CONTENT)
def delete_session(
    code: str,
    teacher: TeacherPrincipal = Depends(get_current_teacher),
    storage: InMemoryStorage = Depends(get_storage),
    settings: Settings = Depends(get_settings),
) -> Response:
    session = storage.get_session(code)
    if not session or session.owner_id != teacher.teacher_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Session not found")
    storage.expire_session(code)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@api_router.post(
    "/teacher/sessions/purge",
    response_model=PurgeSessionsResponse,
)
def purge_sessions(
    teacher: TeacherPrincipal = Depends(get_current_teacher),
    storage: InMemoryStorage = Depends(get_storage),
    settings: Settings = Depends(get_settings),
) -> PurgeSessionsResponse:
    purged = storage.purge_sessions(
        teacher_id=teacher.teacher_id,
        retention_days=settings.data_retention_days,
    )
    return PurgeSessionsResponse(purged=purged)


@api_router.post(
    "/auth/session",
    response_model=AuthSessionResponse,
)
def auth_session(
    payload: AuthSessionRequest,
    request: Request,
    storage: InMemoryStorage = Depends(get_storage),
    settings: Settings = Depends(get_settings),
    rate_limiter: RateLimiter = Depends(get_rate_limiter),
) -> AuthSessionResponse:
    client_ip = request.client.host if request.client else "unknown"
    _apply_rate_limit(
        limiter=rate_limiter,
        key=f"auth:{client_ip}",
        limit=settings.auth_rate_per_minute,
        window=timedelta(minutes=1),
    )
    try:
        binding = storage.bind_candidate(
            session_code=payload.session_code,
            candidate_id=payload.candidate_id,
            device_fingerprint=payload.device_fingerprint,
            agent_version=payload.agent_version,
            token_ttl_minutes=settings.client_token_ttl_minutes,
            poll_interval_seconds=settings.poll_interval_seconds,
        )
    except LookupError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired session code"
        )
    except PermissionError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Device already bound to another candidate",
        )
    except OverflowError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Session reached max candidates",
        )

    session = storage.get_session(payload.session_code)
    if not session:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Session not found"
        )

    return AuthSessionResponse(
        access_token=binding.access_token,
        expires_at=binding.expires_at,
        session=_session_to_summary(session),
        hmac_secret=binding.hmac_secret,
        poll_interval_seconds=binding.poll_interval_seconds,
    )


@api_router.post(
    "/captures",
    response_model=CaptureAcceptedResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def create_capture(
    request: Request,
    binding: CandidateBinding = Depends(get_client_binding),
    storage: InMemoryStorage = Depends(get_storage),
    settings: Settings = Depends(get_settings),
    rate_limiter: RateLimiter = Depends(get_rate_limiter),
) -> CaptureAcceptedResponse:
    _apply_rate_limit(
        limiter=rate_limiter,
        key=f"capture:{binding.access_token}",
        limit=settings.capture_rate_per_minute,
        window=timedelta(minutes=1),
    )
    raw_body = await request.body()
    provided_sig = request.headers.get("x-sm-signature")
    if not provided_sig:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Missing X-SM-Signature"
        )

    provided_sig = provided_sig.lower()
    expected_sig = compute_signature(binding.hmac_secret, raw_body)
    if not hmac_compare(provided_sig, expected_sig):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid payload signature"
        )

    form = await request.form()
    metadata = _parse_json_field(form, "metadata", CaptureMetadata)
    telemetry = _parse_json_field(form, "telemetry", TelemetryPayload)
    actions = _parse_actions_field(form)
    screens = _extract_screen_uploads(form)

    if metadata.session_code != binding.session_code:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Session code mismatch",
        )

    idempotency_key = request.headers.get("idempotency-key")
    received_at = datetime.now(timezone.utc)
    try:
        record = storage.record_capture(
            binding=binding,
            metadata=metadata,
            telemetry=telemetry,
            screens=screens,
            actions=actions,
            received_at=received_at,
            idempotency_key=idempotency_key,
        )
    except LookupError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Session not found")
    except ValueError as exc:
        status_code_map = {
            "sequence_regression": status.HTTP_422_UNPROCESSABLE_ENTITY,
        }
        raise HTTPException(
            status_code=status_code_map.get(str(exc), status.HTTP_400_BAD_REQUEST),
            detail=str(exc),
        )

    next_allowed = max(metadata.captured_at, record.received_at) + timedelta(
        seconds=binding.poll_interval_seconds
    )
    return CaptureAcceptedResponse(
        capture_id=record.capture_id,
        received_at=record.received_at,
        next_allowed_upload=next_allowed,
    )


def _apply_rate_limit(
    limiter: RateLimiter, key: str, limit: int, window: timedelta
) -> None:
    try:
        limiter.check(key=key, limit=limit, window=window)
    except RateLimitError as exc:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Rate limit exceeded",
            headers={"Retry-After": str(exc.retry_after_seconds)},
        ) from exc


def _parse_json_field(form_data, field: str, model):
    payload = form_data.get(field)
    if payload is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"{field} part is required",
        )
    try:
        if isinstance(payload, UploadFile):
            payload_text = payload.file.read().decode()
        else:
            payload_text = str(payload)
        return model.model_validate_json(payload_text)
    except Exception as exc:  # noqa: BLE001 - surface validation errors
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Invalid {field} payload",
        ) from exc


def _parse_actions_field(form_data):
    payload = form_data.get("actions")
    if payload is None:
        return None
    try:
        if isinstance(payload, UploadFile):
            payload_text = payload.file.read().decode()
        else:
            payload_text = str(payload)
        parsed = json.loads(payload_text)
        if parsed is None:
            return None
        if isinstance(parsed, list):
            return parsed
        raise ValueError("actions must be an array")
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Invalid actions payload",
        ) from exc


def _extract_screen_uploads(form_data) -> List[ScreenUploadData]:
    screens: List[UploadFile] = []
    for key in ("screens[]", "screens"):
        screens = form_data.getlist(key) or []
        if screens:
            break
    if not screens:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="At least one screen capture is required",
        )

    uploads: List[ScreenUploadData] = []
    for index, screen in enumerate(screens):
        if not isinstance(screen, UploadFile):
            continue
        filename = screen.filename or f"monitor-{index}.png"
        uploads.append(
            ScreenUploadData(
                filename=filename,
                content_type=screen.content_type or "application/octet-stream",
            )
        )
    return uploads


def _to_capture_record(record) -> CaptureRecord:
    return CaptureRecord(
        capture_id=record.capture_id,
        candidate_id=record.candidate_id,
        captured_at=record.metadata.captured_at,
        screens=[
            CaptureScreen(
                url=artifact.url,
                monitor=artifact.monitor,
                resolution=artifact.resolution,
                dpi=artifact.dpi,
            )
            for artifact in record.screens
        ],
        active_window=record.metadata.active_window,
        active_url=record.metadata.active_url,
        anomaly_score=record.anomaly_score,
    )


def hmac_compare(left: str, right: str) -> bool:
    # Use length-constant comparison to avoid timing leaks.
    if len(left) != len(right):
        return False
    result = 0
    for x, y in zip(left, right):
        result |= ord(x) ^ ord(y)
    return result == 0


def _session_to_summary(session: TeacherSession) -> SessionSummary:
    return SessionSummary(
        code=session.code,
        exam_name=session.exam_name,
        expires_at=session.expires_at,
        max_candidates=session.max_candidates,
    )


def _session_to_response(session: TeacherSession) -> TeacherSessionResponse:
    return TeacherSessionResponse(
        code=session.code,
        expires_at=session.expires_at,
        max_candidates=session.max_candidates,
        created_at=session.created_at,
        is_active=session.is_active(),
    )


def _session_to_list_item(session: TeacherSession) -> TeacherSessionListItem:
    return TeacherSessionListItem(
        code=session.code,
        exam_name=session.exam_name,
        expires_at=session.expires_at,
        max_candidates=session.max_candidates,
        created_at=session.created_at,
        is_active=session.is_active(),
    )


app.include_router(api_router)
