import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi.testclient import TestClient
from requests_toolbelt import MultipartEncoder

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from screenmon_backend import app  # noqa: E402
from screenmon_backend.dependencies import get_storage, reset_state  # noqa: E402
from screenmon_backend.security import compute_signature  # noqa: E402


def setup_function() -> None:
    reset_state()


def test_capture_flow() -> None:
    teacher_headers = {"Authorization": "Bearer teacher-demo-token"}
    expires_at = (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat()

    with TestClient(app) as client:
        resp = client.post(
            "/api/v1/teacher/sessions",
            json={
                "exam_name": "Data Structures Midterm",
                "expires_at": expires_at,
                "max_candidates": 5,
            },
            headers=teacher_headers,
        )
        assert resp.status_code == 201, resp.text
        session_code = resp.json()["code"]
        print("created session", session_code, flush=True)

        auth_resp = client.post(
            "/api/v1/auth/session",
            json={
                "session_code": session_code,
                "candidate_id": "student-1",
                "device_fingerprint": "device-xyz",
                "agent_version": "1.0.0",
            },
        )
        assert auth_resp.status_code == 200, auth_resp.text
        auth_data = auth_resp.json()
        print("authenticated", auth_data["access_token"], flush=True)

        metadata = {
            "captured_at": datetime.now(timezone.utc).isoformat(),
            "session_code": session_code,
            "sequence": 1,
            "active_window": "VSCode",
            "active_url": "https://example.com",
            "recent_urls": ["https://docs.python.org/3/"],
        }
        telemetry = {
            "cpu_percent": 25.5,
            "memory_percent": 48.2,
            "process_list": ["code.exe"],
            "window_switches": 2,
            "restricted_actions": [],
        }
        actions = [{"event": "window_switch", "value": "browser"}]
        encoder = MultipartEncoder(
            fields=[
                ("metadata", ("metadata.json", json.dumps(metadata), "application/json")),
                ("telemetry", ("telemetry.json", json.dumps(telemetry), "application/json")),
                ("actions", ("actions.json", json.dumps(actions), "application/json")),
                (
                    "screens[]",
                    (
                        "monitor-0-1920x1080-100dpi.png",
                        b"fake-png",
                        "image/png",
                    ),
                ),
            ]
        )
        body = encoder.to_string()
        print("generated multipart body", len(body), flush=True)
        capture_resp = client.post(
            "/api/v1/captures",
            content=body,
            headers={
                "Authorization": f"Bearer {auth_data['access_token']}",
                "Content-Type": encoder.content_type,
                "X-SM-Signature": compute_signature(auth_data["hmac_secret"], body),
                "Idempotency-Key": "test-key-1",
            },
        )
        assert capture_resp.status_code == 202, capture_resp.text
        capture_id = capture_resp.json()["capture_id"]
        assert capture_id.startswith("cap_")
        print("capture stored", capture_id, flush=True)

        captures_resp = client.get(
            f"/api/v1/teacher/sessions/{session_code}/captures",
            headers=teacher_headers,
        )
        assert captures_resp.status_code == 200, captures_resp.text
        data = captures_resp.json()
        assert data["captures"][0]["capture_id"] == capture_id
        assert data["captures"][0]["candidate_id"] == "student-1"

        delete_resp = client.delete(
            f"/api/v1/teacher/sessions/{session_code}", headers=teacher_headers
        )
        assert delete_resp.status_code == 204, delete_resp.text
        list_resp = client.get("/api/v1/teacher/sessions", headers=teacher_headers)
        assert list_resp.status_code == 200
        assert list_resp.json()["sessions"][0]["is_active"] is False
        print("flow complete", flush=True)


def test_auth_session_invalid_code() -> None:
    with TestClient(app) as client:
        resp = client.post(
            "/api/v1/auth/session",
            json={
                "session_code": "ABCDE",
                "candidate_id": "someone",
                "device_fingerprint": "device-a",
                "agent_version": "1.0.0",
            },
        )
        assert resp.status_code == 401


def test_purge_sessions() -> None:
    teacher_headers = {"Authorization": "Bearer teacher-demo-token"}
    expires_at = (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat()
    with TestClient(app) as client:
        resp = client.post(
            "/api/v1/teacher/sessions",
            json={
                "exam_name": "Old Exam",
                "expires_at": expires_at,
            },
            headers=teacher_headers,
        )
        assert resp.status_code == 201, resp.text
        code = resp.json()["code"]
        storage = get_storage()
        session = storage.get_session(code)
        assert session
        session.created_at = datetime.now(timezone.utc) - timedelta(days=40)

        purge_resp = client.post("/api/v1/teacher/sessions/purge", headers=teacher_headers)
        assert purge_resp.status_code == 200
        assert purge_resp.json()["purged"] == 1

        list_resp = client.get("/api/v1/teacher/sessions", headers=teacher_headers)
        assert list_resp.status_code == 200
        assert list_resp.json()["sessions"] == []
