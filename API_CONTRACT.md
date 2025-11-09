# ScreenMon API Contract

All endpoints sit under `/api/v1` and require HTTPS. Unless stated otherwise, responses use JSON with snake_case keys.

## Authentication & Security
- **Teacher auth**: Django sessions issue JWTs scoped to the teacher account. Include `Authorization: Bearer <token>` on teacher endpoints.
- **Client auth**: the Windows agent exchanges a 5-character session code for a short-lived signed token via `/auth/session`. Subsequent requests include `Authorization: Bearer <token>` and `X-SM-Signature` (HMAC SHA-256 of the body using the shared secret from the auth response).
- **Idempotency**: client uploads must provide `Idempotency-Key` header (UUID). Duplicate keys return the original response.

## POST /api/v1/auth/session
Exchange a teacher-issued session code for an access token tied to a candidate + device.

### Request Body
```json
{
  "session_code": "AB12Z",
  "candidate_id": "student-4421",
  "device_fingerprint": "c8d1e0c6-29f0-41ab-9b43-ac4bb6f1a112",
  "agent_version": "1.3.0"
}
```

### Success Response (200)
```json
{
  "access_token": "eyJhbGci...",
  "expires_at": "2024-05-07T14:05:00Z",
  "session": {
    "code": "AB12Z",
    "exam_name": "Data Structures Midterm",
    "expires_at": "2024-05-07T15:30:00Z"
  },
  "hmac_secret": "c1f5b27acdf342159812d28a9e7e5f0c",
  "poll_interval_seconds": 15
}
```

### Error Responses
- `400`: missing fields or invalid payload.
- `401`: session code invalid/expired.
- `409`: device already bound to a different candidate for this session.

## POST /api/v1/captures
Upload a capture batch that combines screenshots, telemetry, URL history, and system actions.

### Headers
- `Authorization: Bearer <token>` (client token).
- `X-SM-Signature: <hex>` HMAC over the raw multipart body.
- `Content-Type: multipart/form-data; boundary=...`

### Multipart Parts
1. `metadata` (application/json):
   ```json
   {
     "captured_at": "2024-05-07T13:02:11.234Z",
     "session_code": "AB12Z",
     "sequence": 42,
     "active_window": "VSCode",
     "active_url": "https://stackoverflow.com/questions/",
     "recent_urls": [
       "https://docs.python.org/3/",
       "https://github.com/"
     ]
   }
   ```
2. `telemetry` (application/json):
   ```json
   {
     "cpu_percent": 27.4,
     "memory_percent": 58.1,
     "process_list": ["code.exe", "Teams.exe"],
     "window_switches": 5,
     "restricted_actions": ["screenshot_tool"]
   }
   ```
3. `screens[]` (image/png or image/jpeg, repeat per monitor): file name must encode monitor + dpi, e.g., `monitor-0-1920x1080-100dpi.png`.
4. `actions` (application/json, optional): chronological list of keystrokes/command invocations captured by the agent.

### Success Response (202)
```json
{
  "capture_id": "cap_01HZZ2Y9K9X2N4X0EED3JYJHBV",
  "received_at": "2024-05-07T13:02:11.400Z",
  "next_allowed_upload": "2024-05-07T13:02:25Z"
}
```

### Error Responses
- `401`: invalid/missing token or signature.
- `413`: payload too large (screenshots must be compressed before upload).
- `422`: malformed metadata (e.g., sequence regresses).

## POST /api/v1/teacher/sessions
Create a new session code linked to an exam; only authenticated teachers can call this endpoint.

### Request Body
```json
{
  "exam_name": "Data Structures Midterm",
  "expires_at": "2024-05-07T15:30:00Z",
  "max_candidates": 40
}
```

### Success Response (201)
```json
{
  "code": "Q8L2F",
  "expires_at": "2024-05-07T15:30:00Z",
  "max_candidates": 40,
  "created_at": "2024-05-07T12:59:00Z"
}
```

### Error Responses
- `400`: expiration not provided or in the past.
- `401`: teacher token missing/invalid.
- `409`: teacher already has an active session for the same exam name.

## GET /api/v1/teacher/sessions/{code}/captures
Return paginated capture metadata + links for a session so the Django UI can display them.

### Query Params
- `page` (default 1)
- `page_size` (max 100)
- `candidate_id` (optional filter)

### Success Response (200)
```json
{
  "session": {
    "code": "Q8L2F",
    "exam_name": "Data Structures Midterm",
    "expires_at": "2024-05-07T15:30:00Z"
  },
  "captures": [
    {
      "capture_id": "cap_01HZZ...",
      "candidate_id": "student-4421",
      "captured_at": "2024-05-07T13:02:11.234Z",
      "screens": [
        {
          "url": "https://cdn.screenmon/rendered/cap_01...-m0.png",
          "monitor": 0,
          "resolution": "1920x1080",
          "dpi": 100
        }
      ],
      "active_window": "VSCode",
      "active_url": "https://stackoverflow.com/questions/",
      "anomaly_score": 0.08
    }
  ],
  "pagination": {
    "page": 1,
    "page_size": 20,
    "total_pages": 5
  }
}
```

### Error Responses
- `401`: teacher token missing/invalid.
- `404`: session code not found or not owned by teacher.

## DELETE /api/v1/teacher/sessions/{code}
Expire an active session immediately and revoke all associated client tokens.

### Success Response (204)
No body.

### Error Responses
- `401`: teacher token missing/invalid.
- `404`: session not found.
- `409`: session already expired or closed.

## Rate Limiting
- `POST /auth/session`: 30 requests per minute per IP to prevent brute-force guessing of session codes.
- `POST /captures`: 10 requests per minute per token; exceeding the limit returns `429` with `Retry-After`.

## Webhook (Optional)
Teachers may opt into a webhook per session to receive near-real-time alerts when anomaly scores exceed a threshold. Configure via the Django UI; payload schema mirrors `captures` entries.
