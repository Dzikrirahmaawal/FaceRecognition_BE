# Frontend API Reference

Regenerated from the current backend source under `app/` and verified against a
live instance (`GET /openapi.json`, `GET /health`, `GET /ready`) on 2026-12-16.
This document supersedes earlier revisions; it reflects the code as it exists
today.

## Base URL (local): `http://127.0.0.1:8000`
## API prefix: `/api/v1`
## OpenAPI: `GET /openapi.json` (development only; disabled when `APP_ENV=production`)
## Swagger UI: `GET /docs` (development only)
## ReDoc: `GET /redoc` (development only)
## Content type: `application/json` except face endpoints (`multipart/form-data`)
  and report export (file download)
## Timestamps: ISO-8601, UTC (`Z` / `+00:00` suffix)
## IDs: UUID strings
## Report date boundaries use the configured business timezone (`Asia/Jakarta`)
## Live OpenAPI version: 3.1.0, **45 operations across 45 paths**
## Migration chain: base → 0001_initial_schema → 0002_user_biometric_profiles → 0003_events_and_event_attendance → 0006_department_column → 0007_add_rooms_and_event_room → 0008_add_external_id_unique_constraints → 0009_event_participants
## Alembic version in production database: 0009_event_participants

> Security note: OpenAPI marks only `HTTPBearer` as a security scheme. Face,
> attendance check-in/check-out, and attendance correction use a custom
> dependency, so their OpenAPI operations show `security: null`. They still
> require `Authorization: Bearer <access_token>` or `X-Kiosk-Token: <device_token>`.
> Do not trust the Swagger padlock for those operations.

## Authentication

### Staff (JWT bearer)

1. `POST /api/v1/auth/login` with `{ "username": "<username-or-email>", "password": "<password>" }`.
   `username` accepts either the username or the email address.
2. Store `data.tokens.access_token` in memory and `data.tokens.refresh_token` securely.
3. Send `Authorization: Bearer <access_token>` on staff endpoints.
4. Access tokens expire in 15 minutes; refresh tokens in 7 days (configurable
   via `JWT_ACCESS_TOKEN_EXPIRE_MINUTES` / `JWT_REFRESH_TOKEN_EXPIRE_DAYS`).
   `expires_in` in the token pair is the access-token lifetime in seconds (900).
5. `POST /api/v1/auth/refresh` **rotates** the refresh token: the old token is
   revoked and replaced. Reusing an already-rotated refresh token revokes all
   sessions for the user (`REFRESH_TOKEN_REUSED`) — treat it as force-logout.
6. `POST /api/v1/auth/logout` revokes the supplied refresh token, or all
   sessions when `all_devices` is `true` (bumps the user's `token_version`).
7. Passwords are Argon2id-hashed; creation/update enforces a minimum length of
   12 plus lowercase, uppercase, digit, and special character requirements.
8. Changing a user's password, role, or active state (via
   `PATCH /admin/users/{id}`) bumps `token_version`, revoking all their tokens.

JWT claims issued: `sub` (user UUID), `role`, `tv` (token version), `type`
(`access` / `refresh`), `iss`, `iat`, `nbf`, `exp`, `jti`. Only access tokens
are accepted by bearer-protected endpoints.

### Kiosk device (opaque token)

1. A SUPER_ADMIN creates a kiosk via `POST /api/v1/kiosks`.
2. The response contains `data.device_token` exactly once (format
   `kiosk_<random>`). Store it on the device.
3. Send `X-Kiosk-Token: <device_token>` (do not also send a bearer token — the
   kiosk header takes priority over `Authorization` when both are present).
4. Kiosk tokens are accepted **only** by:
   - `POST /api/v1/face/enroll`
   - `POST /api/v1/face/identify`
   - `POST /api/v1/face/verify`
   - `POST /api/v1/face/liveness`
   - `POST /api/v1/attendance/check-in`
   - `POST /api/v1/attendance/check-out`
5. Kiosks bypass role permission checks on those operations but are still
   subject to kiosk active-state checks (`INVALID_KIOSK_TOKEN`,
   `KIOSK_DISABLED`) and `kiosk_id` matching (`KIOSK_MISMATCH`).
6. Attendance correction is staff-only (`allow_kiosk=False`). Face profile
   deletion and all list/CRUD endpoints require a staff JWT.
7. `last_seen_at` is refreshed (at most once per 60 s) on any kiosk-authenticated
   request; there is no explicit heartbeat endpoint.

### Unsupported Endpoints

The following endpoints are **not implemented** in the backend:

| Endpoint | HTTP Method | Status | Notes |
|---|---|---|---|
| `POST /api/v1/auth/face-profile` | POST | **404 Not Found** | Awaiting backend implementation |
| `POST /api/v1/auth/face-login` | POST | **404 Not Found** | Awaiting backend implementation |

> **Frontend action:** Do not call these endpoints. They will return 404 Not Found. Frontend integration for these requires separate backend implementation.

### Administrator/User Biometric Authentication

> **Important:** The following endpoints are **not currently available** in the backend:

> - `POST /api/v1/auth/face-profile` — Not implemented; returns 404 Not Found
> - `POST /api/v1/auth/face-login` — Not implemented; returns 404 Not Found

> **Frontend guidance:** Do not call these unavailable endpoints. The supported login flow remains username/password authentication via `POST /api/v1/auth/login`. Frontend developers must not attempt to work around these gaps by calling visitor face enrollment or identification endpoints.

Biometric authentication (face profile / face login) requires a separate backend implementation and API contract. Coordinate with backend developers for timeline and design specifications.

### Login response shape

```json
{
  "success": true,
  "message": "Login successful",
  "data": {
    "user": {
      "id": "00000000-0000-0000-0000-000000000000",
      "username": "<username>",
      "email": "<email>",
      "full_name": "<full name>",
      "role": "SUPER_ADMIN",
      "is_active": true,
      "last_login_at": null
    },
    "tokens": {
      "access_token": "<jwt-token>",
      "refresh_token": "<refresh-token>",
      "token_type": "Bearer",
      "expires_in": 900
    }
  }
}
```

## Rooms

| Need | Endpoint | Auth |
|---|---|---|
| List rooms | `GET /api/v1/rooms` | `kiosk:read` or staff JWT |
| Get room | `GET /api/v1/rooms/{room_id}` | `kiosk:read` or staff JWT |
| Create room | `POST /api/v1/rooms` | `kiosk:manage` or staff JWT |
| Update room | `PATCH /api/v1/rooms/{room_id}` | `kiosk:manage` or staff JWT |
| Deactivate room | `DELETE /api/v1/rooms/{room_id}` | `kiosk:manage` or staff JWT |

Room model: `id`, `name` (unique, trimmed and collapsed on save),
`external_room_id` (optional, cross-system ID), `is_active`,
`created_at`, `updated_at`, `deleted_at` (soft delete, NULL if active).
Filtered unique index on `external_room_id` when non-NULL.
Names are normalized on create/update: trim leading/trailing whitespace and
collapse internal spaces. 409 error on duplicate normalized name.

## Authentication (continued)

### Kiosk vs admin (staff) token usage

| Capability | Staff JWT | `X-Kiosk-Token` |
|---|---|---|
| Face enroll | yes (`face:enroll`) | yes |
| Face identify | yes (`face:identify`) | yes |
| Face verify | yes (`face:verify`) | yes |
| Liveness | yes (`face:identify`) | yes |
| Attendance check-in | yes (`attendance:write`) | yes (with kiosk token) |
| Kiosk room assignment | `kiosk:manage` | — |
| Visitors / visits / reports / kiosks / admin | yes (role-dependent) | no |

Implement two separate API clients:

- **Staff client**: bearer interceptor, refresh, role-aware navigation.
- **Kiosk client**: static kiosk token header, camera capture, retry with
  idempotency keys, no login UI.

Never send both `Authorization` and `X-Kiosk-Token` on the same request: the
backend treats the kiosk header as authoritative.

## Visitor management

| Need | Endpoint | Auth |
|---|---|---|
| Visitor list + search/filter | `GET /api/v1/visitors?page=&page_size=&search=&is_active=` | `visitor:read` |
| Visitor detail | `GET /api/v1/visitors/{visitor_id}` | `visitor:read` |
| Register visitor | `POST /api/v1/visitors` | `visitor:write` |
| Edit visitor | `PUT /api/v1/visitors/{visitor_id}` | `visitor:write` |
| Deactivate visitor | `DELETE /api/v1/visitors/{visitor_id}` | `visitor:delete` |
| Face enrollment status | `has_active_face_profile` in `VisitorOut` | `visitor:read` |
| Consent history | `GET /api/v1/visitors/{visitor_id}/consents` | `privacy:manage` |
| Withdraw biometric consent | `POST /api/v1/visitors/{visitor_id}/biometric/withdraw` | `privacy:manage` |
| Erase biometric data | `DELETE /api/v1/visitors/{visitor_id}/biometric` | `privacy:manage` |

Recommended UX: the visitor detail page combines `VisitorOut`, consents, and
the visitor's visits (`GET /visits?visitor_id=`). Deactivation is soft; label it
"Deactivate", not "Delete". Deactivation also deactivates active face profiles,
so face flows stop matching immediately.

Visitor create shape:

```json
{
  "full_name": "John Doe",
  "company_name": "Acme Corp",
  "job_title": "Engineer",
  "department": "Engineering"
}
```

Visitor update shape:

```json
{
  "full_name": "John Doe",
  "is_active": true
}
```

Visitor Out shape:

```json
{
  "id": "00000000-0000-0000-0000-000000000000",
  "visitor_code": "VC-001",
  "full_name": "John Doe",
  "company_name": "Acme Corp",
  "job_title": "Engineer",
  "department": "Engineering",
  "is_active": true,
  "has_active_face_profile": true,
  "photo_url": "https://example.com/photos/visitor-uuid.jpg" /* optional, may be null */,
  "created_at": "2026-12-16T10:00:00Z",
  "updated_at": "2026-12-16T10:00:00Z"
}
```

## Visit management

| Need | Endpoint | Auth |
|---|---|---|
| List/filter visits | `GET /api/v1/visits?status=&visitor_id=&date_from=&date_to=&search=` | `visit:read` |
| Visit detail | `GET /api/v1/visits/{visit_id}` | `visit:read` |
| Create visit | `POST /api/v1/visits` | `visit:write` |
| Edit open visit | `PUT /api/v1/visits/{visit_id}` | `visit:write` |
| Cancel waiting visit | `POST /api/v1/visits/{visit_id}/cancel` | `visit:write` |

Visit state machine (current implementation):

- `WAITING -> CHECKED_IN -> CHECKED_OUT`.
- Only `WAITING` visits can be cancelled to `CANCELLED`.
- Cancelling any visit returns `409 VISIT_ALREADY_CLOSED` if already
  `CHECKED_OUT`/`CANCELLED`, or `409 VISIT_ALREADY_CANCELLED` if already
  cancelled. Closed (`CHECKED_OUT`/`CANCELLED`) visits cannot be edited
  (`409 VISIT_NOT_EDITABLE`).
- A visitor may have at most one active (`WAITING` or `CHECKED_IN`) visit
  (`409 ACTIVE_VISIT_EXISTS`).

Visit create shape:

```json
{
  "visitor_id": "00000000-0000-0000-0000-000000000000",
  "purpose": "Daily meeting"
}
```

Visit Out shape:

```json
{
  "id": "00000000-0000-0000-0000-000000000000",
  "visitor_id": "00000000-0000-0000-0000-000000000000",
  "visitor": {
    "id": "00000000-0000-0000-0000-000000000000",
    "visitor_code": "VC-001",
    "full_name": "John Doe"
  },
  "purpose": "Daily meeting",
  "visit_status": "WAITING",
  "check_in_at": null,
  "check_out_at": null,
  "created_at": "2026-12-16T10:00:00Z",
  "updated_at": "2026-12-16T10:00:00Z"
}
```

### Attendance check-in

| Need | Endpoint | Auth |
|---|---|---|
| Manual check-in (reception) | `POST /api/v1/attendance/check-in` with `method: "MANUAL"` | Staff JWT, `attendance:write` |
| Face check-in | `POST /api/v1/attendance/check-in` with `method: "FACE"` | Staff JWT or kiosk token |

**Check-in only (no check-out):** The system operates as **check-in only** (no check-out endpoint or UI for kiosk/operators). Visitors remain `CHECKED_IN` across different meetings or events on the same day. There is no public check-out action—any visit closing is automatic and internal, preserving all prior `attendance_logs`. The only exception is `POST /api/v1/visits/{visit_id}/cancel`, which is restricted to `SUPER_ADMIN` and terminates a visit entirely (not a check-out).

Always send `Idempotency-Key` on retries. Reuse the same key only for the
identical payload and only within the same operation. Handle
`ALREADY_CHECKED_IN_EVENT` (duplicate check-in to the same event today),
`ALREADY_CHECKED_IN` (duplicate check-in to the same visit / same meeting),
`ALREADY_CHECKED_OUT`, `NOT_CHECKED_IN`,
`NO_ACTIVE_VISIT`, `BIOMETRIC_AUTHORIZATION_REQUIRED`,
`KIOSK_MISMATCH`, `ACTIVE_VISIT_EXISTS`, `DUPLICATE_ATTENDANCE`,
`IDEMPOTENCY_KEY_REUSED`, and `IDEMPOTENCY_KEY_CONFLICT` with specific UI messages.
A check-in can implicitly create a visit if the visitor has no active waiting visit.

**Note on `meeting_source` casing:** The backend normalizes `meeting_source` via `.upper()`, so the FE may send either `"portal"` or `"PORTAL"`—both are accepted.
Checking into a different event/meeting while already `CHECKED_IN` is allowed;
only duplicate check-ins into the same event/meeting are rejected.

### Attendance check-out

| Need | Endpoint | Auth |
|---|---|---|
| Manual check-out | `POST /api/v1/attendance/check-out` with `method: "MANUAL"` | Staff JWT or kiosk token |
| Face check-out | `POST /api/v1/attendance/check-out` with `method: "FACE"` | Staff JWT or kiosk token |

## Events management

| Need | Endpoint | Auth |
|---|---|---|
| Create event | `POST /api/v1/events` | Staff JWT, `event:manage` |
| List events | `GET /api/v1/events?page=&page_size=&search=&is_active=&include_deleted=` | Staff JWT, `event:read` |
| Get event | `GET /api/v1/events/{event_id}` | Staff JWT, `event:read` |
| Update event | `PATCH /api/v1/events/{event_id}` | Staff JWT, `event:manage` |
| Check-in to event | `POST /api/v1/attendance/check-in` with `method: "MANUAL"` or `method: "FACE"` | Staff JWT, `attendance:write`; or kiosk token |
| Available events today | `GET /api/v1/events/available` | Any auth (`allow_kiosk=True`) |

Event model now includes `room_id` (FK → rooms, nullable, SET NULL on delete)
and `external_event_id` (optional, cross-system identification for future
company portal integration). Filtered unique index on `external_event_id`
prevents duplicates when non-NULL.

Event create shape:

```json
{
  "name": "Company Meeting",
  "description": "Quarterly all-hands meeting",
  "location": "Conference Room A",
  "starts_at": "2026-12-15T09:00:00Z",
  "ends_at": "2026-12-15T17:00:00Z",
  "room_id": "00000000-0000-0000-0000-000000000000",
  "external_event_id": "EXT-2026-1234"
}
```

Event Out shape:

```json
{
  "id": "00000000-0000-0000-0000-000000000000",
  "name": "Company Meeting",
  "description": "Quarterly all-hands meeting",
  "location": "Conference Room A",
  "starts_at": "2026-12-15T09:00:00Z",
  "ends_at": "2026-12-15T17:00:00Z",
  "is_active": true,
  "room_id": "00000000-0000-0000-0000-000000000000",
  "external_event_id": "EXT-2026-1234",
  "created_by": "00000000-0000-0000-0000-000000000000",
  "created_at": "2026-12-16T10:00:00Z",
  "updated_at": "2026-12-16T10:00:00Z",
  "deleted_at": null
}
```

Available events shape (returned by `GET /api/v1/events/available` and
`GET /api/v1/rooms/available`):

```json
{
  "id": "00000000-0000-0000-0000-000000000000",
  "name": "Company Meeting",
  "starts_at": "2026-12-15T09:00:00Z",
  "ends_at": "2026-12-15T17:00:00Z",
  "location": "Conference Room A",
  "room_id": "00000000-0000-0000-0000-000000000000",
  "external_event_id": "EXT-2026-1234"
}
```

### Attendance history

| Need | Endpoint | Auth |
|---|---|---|
| Paginated history | `GET /api/v1/attendance?page=&page_size=&visitor_id=&event_type=&date_from=&date_to=&kiosk_id=` | `attendance:read` |
| Detail | `GET /api/v1/attendance/{attendance_id}` | `attendance:read` |
| Correct timestamp | `POST /api/v1/admin/attendance/{attendance_id}/correct` | `attendance:correct` (staff only) |

Corrections are append-only records (`is_correction: true`,
`correction_of_id`) and cannot change the event type (`422 UNSUPPORTED_CORRECTION`)
or correct a correction (`409 INVALID_CORRECTION_TARGET`). Show both original and
correction rows. `confidence_score` is a string in this list view.

## Reports

| Need | Endpoint | Auth |
|---|---|---|
| Daily attendance report | `GET /api/v1/reports/attendance/daily` | `report:read` |
| Monthly attendance report | `GET /api/v1/reports/attendance/monthly` | `report:read` |
| Visitor activity report | `GET /api/v1/reports/visitors?search=&limit=` | `report:read` |
| CSV/XLSX export | `GET /api/v1/reports/attendance/export` | `report:read` |
| Event summary | `GET /api/v1/reports/events/summary` | `report:read` |
| Event guests list | `GET /api/v1/reports/events/{event_id}/guests` | `report:read` |
| Event guests (all, no pagination) | `GET /api/v1/reports/events/{event_id}/guests` (no pagination) | `report:read` |
| Event attendance Excel export | `GET /api/v1/reports/events/export` | `report:read` |

Excel export generates a workbook with a "Ringkasan" summary sheet and one sheet
per event. Each sheet columns: `No, Nama, Jabatan, Instansi, No. Telepon,
Jam Masuk`. Quietly sanitizes cell values starting with `=+-@` by
prepending `'`. Filenames: `laporan-kehadiran-acara-{date}.xlsx`.

Daily exports default to the last 30 local days; monthly exports default to the
current month; visitor exports cap at 2000 rows. CSV is UTF-8 with BOM
(Excel-friendly).

## Administration

| Area | Endpoints | Auth |
|---|---|---|
| Users | `GET/POST /api/v1/admin/users`, `PATCH /api/v1/admin/users/{user_id}` | `user:manage` |
| Audit logs | `GET /api/v1/admin/audit-logs` | `audit:read` |
| Consent/privacy | visitor consent endpoints | `privacy:manage` |
| Attendance correction | `POST /api/v1/admin/attendance/{id}/correct` | `attendance:correct` |

Only `SUPER_ADMIN` holds `user:manage` and `kiosk:manage`. Changing a user's
password, role, or active state revokes their sessions immediately.

## Face recognition kiosk workflow

| Step | Endpoint | Auth |
|---|---|---|
| Liveness pre-check | `POST /api/v1/face/liveness` | Kiosk token or staff JWT (`face:identify`) |
| Identify visitor | `POST /api/v1/face/identify` | Kiosk token or staff JWT (`face:identify`) |
| Verify a known visitor | `POST /api/v1/face/verify` | Kiosk token or staff JWT (`face:verify`) |
| Enroll a new face | `POST /api/v1/face/enroll` | Kiosk token or staff JWT (`face:enroll`) |
| Check in | `POST /api/v1/attendance/check-in` | Kiosk token or staff JWT |

Recommended kiosk flow: capture image -> `identify` (which internally enforces
liveness and quality) -> if `MATCHED` and no active visit, `check-in`; if the
visitor already has an active `CHECKED_IN` visit. If
`REVIEW_REQUIRED`, route to a staff review queue. Enrollment requires
`consent_granted=true`. The kiosk client must send `X-Kiosk-Token` and never a
staff JWT.

**Liveness:** The backend runs passive anti-spoofing on every face image during
enrollment, identification, and verification. If liveness fails, the request is
rejected with `422 LIVENESS_FAILED`. The frontend should handle this by
prompting the user to recapture under better lighting or with a real face (not
a photo or screen). The liveness provider is configured via
`FACE_LIVENESS_PROVIDER`; in `shadow` mode, liveness runs but does not block
(useful for score collection before enabling enforcement).

Kiosk check-in flows use the assigned `room_id` to determine which event/room
the visitor is checking into. If the kiosk has no `room_id` assigned, the
system falls back to checking events active today. The `available_events`
endpoint returns events that are active today and associated with the kiosk's
room (if any).

## Kiosk management

| Need | Endpoint | Auth |
|---|---|---|
| List kiosks | `GET /api/v1/kiosks?page=&page_size=&is_active=` | `kiosk:read` |
| Kiosk detail | `GET /api/v1/kiosks/{kiosk_id}` | `kiosk:read` |
| Register kiosk | `POST /api/v1/kiosks` | `kiosk:manage` |
| Enable/disable kiosk | `PATCH /api/v1/kiosks/{kiosk_id}/status` | `kiosk:manage` |
| Get kiosk settings | `GET /api/v1/kiosks/{kiosk_id}/settings` | `kiosk:manage` |
| Update kiosk settings | `PUT /api/v1/kiosks/{kiosk_id}/settings` | `kiosk:manage` |

The creation response contains `device_token` once. Build a one-time
"provisioning" screen that shows the token and requires the operator to copy it
to the kiosk before dismissing. Never re-fetch or display it later. There is no
token rotation endpoint; a lost token currently requires disabling the kiosk.
`last_seen_at` updates passively on kiosk calls.

Kiosk room assignment: kiosks can be assigned to a `room_id` via server-side
logic. The kiosk's `room_id` determines which event/room the visitor is
checking into during face-based check-in. If a kiosk has no `room_id`,
check-in defaults to events active today.

### Kiosk settings and device metadata

`GET /api/v1/kiosks/{kiosk_id}/settings` (staff `kiosk:manage`) returns the
persisted kiosk settings:

```json
{
  "match_threshold": 0.6,
  "liveness_enabled": true,
  "auto_reset_seconds": 30
}
```

`PUT /api/v1/kiosks/{kiosk_id}/settings` (staff `kiosk:manage`) updates only
the provided fields. Validation constraints:

- `match_threshold`: number, `0 < value <= 1`
- `liveness_enabled`: boolean
- `auto_reset_seconds`: integer, `1 <= value <= 3600`

Invalid values are rejected with `422`. Missing kiosks return `404`.
Kiosk identity, `kiosk_code`, and the device token cannot be changed through
these endpoints.

Kiosk responses (list/detail/create) also include `device_type` (nullable
string, `None` for existing records), plus the persisted settings
`match_threshold`, `liveness_enabled`, and `auto_reset_seconds`.

These settings are persisted centrally on the kiosk record. They are not yet
consumed by the runtime face recognition / liveness workflows (which use the
global configuration); see the GAP 5 final report for the limitation.

## Data dependencies between modules

- Create a visitor before a visit, face enrollment, or attendance.
- Create a kiosk and deliver its `device_token` before kiosk check-in/out.
- Enroll a face (with consent) before face identification/verification will
  match that visitor.
- A `CHECK_IN` requires an active (non-cancelled, non-checked-out) visit or
  creates one automatically.
- Biometric consent withdrawal/deletion deactivates active face profiles, so
  face flows stop matching immediately.
- Reports and the dashboard depend on visits and attendance logs existing.
- Events are associated with rooms via `room_id`; kiosks are assigned to rooms
  via `room_id`; room assignment is optional and set server-side.

## Recommended consumption order

1. **Foundation**: `/health`, `/ready`, login/refresh/logout/me, envelope and
   error handling, 401 refresh interceptor, role gating.
2. **Read-only staff shell**: dashboard (`/reports/dashboard`), visitors list,
   visits list, attendance list. Safe to ship first; no writes.
3. **Visitor and visit workflows**: create/edit/deactivate visitor, create/edit
   visit, cancel waiting visit.
4. **Attendance workflows**: manual check-in/out with idempotency keys,
   attendance detail, correction (admin only).
5. **Reports**: daily/monthly/visitors views, blob export.
6. **Administration**: users, kiosks (including one-time token
   provisioning), audit logs.
7. **Privacy/consent**: per-visitor consent history, withdraw, biometric erase.
8. **Kiosk client**: face capture UI, liveness, identify/verify, enroll,
   check-in/out with kiosk token and retries.
9. **Rooms**: create/manage rooms, assign kiosks to rooms, view available rooms.
10. **Events**: create/manage events with room associations, check-in to events.

## Current backend limitations and gaps

These are not present in the backend today. Do not build UI that assumes them.

1. **Seed/admin bootstrap in UI** — no public signup or first-admin endpoint.
   Provision the first SUPER_ADMIN out of band (`scripts/create_superadmin.py`).
2. **Consent grant endpoint** — consent is only recorded as part of
   `POST /face/enroll`. There is no standalone "record privacy notice" call.
3. **Consent history pagination/filtering** — `GET /visitors/{id}/consents`
   returns all records with no pagination.
4. **Face profile list/detail by visitor** — only `has_active_face_profile` is
   exposed; the only profile endpoint is deletion.
5. **Kiosk token rotation** — no rotate/regenerate/revoke-token endpoint. A lost
   token currently requires disabling the kiosk.
6. **User deletion** — only deactivation via `PATCH /admin/users/{id}`.
7. **Self-service profile/password change** — no `/auth/me` update or
   change-password endpoint; admins use `PATCH /admin/users/{id}`.
8. **Room/event/kiosk seeding** — no endpoint to pre-populate rooms or assign
   kiosks to rooms; database must be seeded out of band.
9. **External identifier validation** — `external_room_id` and `external_event_id`
   are optional on create; the frontend should not assume they are always
   populated.
10. **Room capacity tracking** — rooms have no capacity field or enforcement.
11. **Portal synchronization** — `external_room_id` and `external_event_id`
    are placeholders for future company portal integration. The portal API is
    under development; these fields are optional and the frontend should not
    rely on them being populated. Synchronization logic will be added in a
    future integration effort.
12. **Real-time updates** — no WebSocket/SSE; polling only.
13. **Visitor photo/avatar** — no image URL or thumbnail field; embeddings are
    never exposed.
14. **Bulk visitor import/export** — only report export exists.
15. **Audit log export** — not available.
16. **System settings / policy management** — no endpoint for thresholds,
    retention, or consent policy text.
17. **Notifications** — no email/SMS/notification endpoints.
18. **Report filters by kiosk** — reports accept date/year/
    month/search/limit only.
19. **Dashboard time range parameter** — the dashboard is fixed to "today".
20. **Kiosk heartbeat endpoint** — `last_seen_at` is updated implicitly on
    authenticated kiosk calls; there is no explicit heartbeat.
21. **Attendance correction of event type** — append-only timestamp corrections
    only (`UNSUPPORTED_CORRECTION`).
22. **Cross-room rules** — no restrictions on which room a visitor can check
    into, or guest restrictions per room.

## Verified vs unverified in this task

- Verified live: `/health`, `/ready`, `/openapi.json` (45 operations / 45
  paths), `/docs`, CORS preflight, 401/404/422 envelopes.
- Verified from source and tests: all endpoint contracts, RBAC, error codes,
  reporting behavior, and the SQL Server schema structure.
- Not verified live: authenticated reads/writes and any mutation, because no
  credentials were used and destructive operations are out of scope.

> **Frontend guidance:** The company portal is the source of truth for room and
> approved meeting data. The fields `rooms.external_room_id` and
> `events.external_event_id` are reserved for future portal integration. The
> frontend should not assume these fields are always populated. Coordinate with
> company IT for portal integration details and timeline.