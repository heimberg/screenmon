"""In-memory persistence layer backing the demo backend."""

from __future__ import annotations

import re
import secrets
import threading
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from random import random
from typing import Any, Dict, List, Optional, Tuple

from .models import CaptureMetadata, TelemetryPayload
from .security import generate_hmac_secret, generate_session_code, generate_token


@dataclass(slots=True)
class TeacherSession:
    code: str
    exam_name: str
    expires_at: datetime
    max_candidates: Optional[int]
    created_at: datetime
    owner_id: str
    revoked_at: Optional[datetime] = None

    def is_active(self, now: Optional[datetime] = None) -> bool:
        if now is None:
            now = datetime.now(timezone.utc)
        return self.revoked_at is None and self.expires_at > now


@dataclass(slots=True)
class CandidateBinding:
    session_code: str
    candidate_id: str
    device_fingerprint: str
    agent_version: str
    access_token: str
    expires_at: datetime
    hmac_secret: str
    poll_interval_seconds: int

    def is_expired(self, now: Optional[datetime] = None) -> bool:
        if now is None:
            now = datetime.now(timezone.utc)
        return now >= self.expires_at


@dataclass(slots=True)
class ScreenUploadData:
    filename: str
    content_type: str


@dataclass(slots=True)
class ScreenArtifact:
    url: str
    monitor: int
    resolution: str
    dpi: int
    filename: str
    content_type: str


@dataclass(slots=True)
class CaptureRecordInternal:
    capture_id: str
    session_code: str
    candidate_id: str
    metadata: CaptureMetadata
    telemetry: TelemetryPayload
    screens: List[ScreenArtifact]
    actions: List[Dict[str, Any]]
    received_at: datetime
    anomaly_score: float


_SCREEN_PATTERN = re.compile(
    r"monitor-(?P<monitor>\d+)-(?P<resolution>\d+x\d+)-(?P<dpi>\d+)dpi",
    re.IGNORECASE,
)


class InMemoryStorage:
    """Non-persistent store for sessions, bindings, and captures."""

    def __init__(self) -> None:
        self._sessions: Dict[str, TeacherSession] = {}
        self._bindings_by_token: Dict[str, CandidateBinding] = {}
        self._bindings_by_session_candidate: Dict[Tuple[str, str], CandidateBinding] = {}
        self._device_claims: Dict[Tuple[str, str], str] = {}
        self._captures: Dict[str, List[CaptureRecordInternal]] = {}
        self._idempotency: Dict[str, CaptureRecordInternal] = {}
        self._capture_sequences: Dict[Tuple[str, str], int] = {}
        self._lock = threading.RLock()

    def create_session(
        self,
        exam_name: str,
        expires_at: datetime,
        max_candidates: Optional[int],
        teacher_id: str,
    ) -> TeacherSession:
        now = datetime.now(timezone.utc)
        if expires_at <= now:
            raise ValueError("expires_at must be in the future")

        with self._lock:
            code = self._generate_unique_code()
            session = TeacherSession(
                code=code,
                exam_name=exam_name,
                expires_at=expires_at,
                max_candidates=max_candidates,
                created_at=now,
                owner_id=teacher_id,
            )
            self._sessions[code] = session
            return session

    def get_session(self, code: str) -> Optional[TeacherSession]:
        with self._lock:
            return self._sessions.get(code)

    def expire_session(self, code: str) -> None:
        with self._lock:
            session = self._sessions.get(code)
            if not session:
                raise LookupError("session_not_found")
            session.revoked_at = datetime.now(timezone.utc)
            self._revoke_bindings_for_session(session.code)

    def bind_candidate(
        self,
        session_code: str,
        candidate_id: str,
        device_fingerprint: str,
        agent_version: str,
        token_ttl_minutes: int,
        poll_interval_seconds: int,
    ) -> CandidateBinding:
        now = datetime.now(timezone.utc)
        with self._lock:
            session = self._sessions.get(session_code)
            if not session or not session.is_active(now):
                raise LookupError("invalid_session_code")

            device_key = (session_code, device_fingerprint)
            if (
                device_key in self._device_claims
                and self._device_claims[device_key] != candidate_id
            ):
                raise PermissionError("device_already_bound")

            binding_key = (session_code, candidate_id)
            binding = self._bindings_by_session_candidate.get(binding_key)
            if binding and not binding.is_expired(now):
                return binding

            if (
                binding is None
                and session.max_candidates is not None
                and self._candidate_count(session_code) >= session.max_candidates
            ):
                raise OverflowError("max_candidates_reached")

            access_token = generate_token()
            hmac_secret = generate_hmac_secret()
            expires_at = now + timedelta(minutes=token_ttl_minutes)
            binding = CandidateBinding(
                session_code=session_code,
                candidate_id=candidate_id,
                device_fingerprint=device_fingerprint,
                agent_version=agent_version,
                access_token=access_token,
                expires_at=expires_at,
                hmac_secret=hmac_secret,
                poll_interval_seconds=poll_interval_seconds,
            )
            self._bindings_by_session_candidate[binding_key] = binding
            self._bindings_by_token[access_token] = binding
            self._device_claims[device_key] = candidate_id
            return binding

    def get_binding_by_token(self, token: str) -> Optional[CandidateBinding]:
        with self._lock:
            binding = self._bindings_by_token.get(token)
            if not binding:
                return None
            if binding.is_expired():
                self._release_binding(binding)
                return None
            return binding

    def record_capture(
        self,
        binding: CandidateBinding,
        metadata: CaptureMetadata,
        telemetry: TelemetryPayload,
        screens: List[ScreenUploadData],
        actions: Optional[List[Dict[str, Any]]],
        received_at: datetime,
        idempotency_key: Optional[str],
    ) -> CaptureRecordInternal:
        with self._lock:
            if idempotency_key and idempotency_key in self._idempotency:
                return self._idempotency[idempotency_key]

            session = self._sessions.get(metadata.session_code)
            if not session or not session.is_active(received_at):
                raise LookupError("session_not_found")

            seq_key = (metadata.session_code, binding.candidate_id)
            last_sequence = self._capture_sequences.get(seq_key, -1)
            if metadata.sequence <= last_sequence:
                raise ValueError("sequence_regression")

            capture_id = f"cap_{secrets.token_hex(12)}"
            screen_artifacts = self._build_screen_artifacts(capture_id, screens)
            record = CaptureRecordInternal(
                capture_id=capture_id,
                session_code=metadata.session_code,
                candidate_id=binding.candidate_id,
                metadata=metadata,
                telemetry=telemetry,
                screens=screen_artifacts,
                actions=list(actions or []),
                received_at=received_at,
                anomaly_score=round(random(), 2),
            )

            self._captures.setdefault(metadata.session_code, []).append(record)
            self._capture_sequences[seq_key] = metadata.sequence
            if idempotency_key:
                self._idempotency[idempotency_key] = record
            return record

    def list_captures(
        self,
        session_code: str,
        page: int,
        page_size: int,
        candidate_id: Optional[str] = None,
    ) -> Tuple[TeacherSession, List[CaptureRecordInternal], int]:
        if page < 1 or page_size < 1:
            raise ValueError("invalid_pagination")

        with self._lock:
            session = self._sessions.get(session_code)
            if not session:
                raise LookupError("session_not_found")

            captures = list(self._captures.get(session_code, []))
            if candidate_id:
                captures = [cap for cap in captures if cap.candidate_id == candidate_id]

            total = len(captures)
            start = (page - 1) * page_size
            end = start + page_size
            return session, captures[start:end], total

    def list_sessions(self, teacher_id: str) -> List[TeacherSession]:
        with self._lock:
            sessions = [
                session
                for session in self._sessions.values()
                if session.owner_id == teacher_id
            ]
            sessions.sort(key=lambda session: session.created_at, reverse=True)
            return sessions

    def purge_sessions(self, teacher_id: str, retention_days: int) -> int:
        cutoff = datetime.now(timezone.utc) - timedelta(days=retention_days)
        with self._lock:
            codes_to_delete = [
                code
                for code, session in self._sessions.items()
                if session.owner_id == teacher_id and session.created_at < cutoff
            ]
            for code in codes_to_delete:
                self._delete_session(code)
            return len(codes_to_delete)

    def _candidate_count(self, session_code: str) -> int:
        return sum(
            1
            for (code, _), binding in self._bindings_by_session_candidate.items()
            if code == session_code and not binding.is_expired()
        )

    def _generate_unique_code(self) -> str:
        for _ in range(50):
            code = generate_session_code()
            if code not in self._sessions:
                return code
        raise RuntimeError("unable_to_generate_session_code")

    def _release_binding(self, binding: CandidateBinding) -> None:
        token = binding.access_token
        self._bindings_by_token.pop(token, None)
        binding_key = (binding.session_code, binding.candidate_id)
        existing = self._bindings_by_session_candidate.get(binding_key)
        if existing is binding:
            self._bindings_by_session_candidate.pop(binding_key, None)
        device_key = (binding.session_code, binding.device_fingerprint)
        if self._device_claims.get(device_key) == binding.candidate_id:
            self._device_claims.pop(device_key, None)

    def _revoke_bindings_for_session(self, session_code: str) -> None:
        tokens_to_remove = [
            token for token, binding in self._bindings_by_token.items() if binding.session_code == session_code
        ]
        for token in tokens_to_remove:
            binding = self._bindings_by_token.get(token)
            if binding:
                self._release_binding(binding)

    def _delete_session(self, code: str) -> None:
        self._revoke_bindings_for_session(code)
        self._sessions.pop(code, None)
        self._captures.pop(code, None)
        to_delete = [
            key for key in self._capture_sequences.keys() if key[0] == code
        ]
        for key in to_delete:
            self._capture_sequences.pop(key, None)
        device_keys = [key for key in self._device_claims if key[0] == code]
        for key in device_keys:
            self._device_claims.pop(key, None)

    def _build_screen_artifacts(
        self, capture_id: str, uploads: List[ScreenUploadData]
    ) -> List[ScreenArtifact]:
        artifacts: List[ScreenArtifact] = []
        for index, upload in enumerate(uploads):
            filename = upload.filename or f"monitor-{index}.png"
            match = _SCREEN_PATTERN.search(filename)
            if match:
                monitor = int(match.group("monitor"))
                resolution = match.group("resolution")
                dpi = int(match.group("dpi"))
            else:
                monitor = index
                resolution = "unknown"
                dpi = 96
            artifacts.append(
                ScreenArtifact(
                    url=f"https://cdn.screenmon.local/{capture_id}/{filename}",
                    monitor=monitor,
                    resolution=resolution,
                    dpi=dpi,
                    filename=filename,
                    content_type=upload.content_type or "application/octet-stream",
                )
            )
        return artifacts
