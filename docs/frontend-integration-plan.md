# Frontend Integration Plan

Companion to `docs/frontend-api-reference.md` and `docs/frontend-api-types.ts`.

Scope: what a Vue.js (or any SPA) frontend can consume today, in what order,
and what is missing. No backend or database changes are proposed here.

Regenerated on 2026-12-16 from the current backend source and live OpenAPI
(45 operations across 45 paths). Migration chain:
base → 0001_initial_schema → 0002_user_biometric_profiles → 0003_events_and_event_attendance → 0006_department_column → 0007_add_rooms_and_event_room → 0008_add_external_id_unique_constraints → 0009_event_participants. Supersedes earlier revisions.

## Readiness summary

- Backend is live and healthy: `/health` 200, `/ready` 200 (SQL Server + mock
  face + mock liveness in the current development configuration).
- OpenAPI 3.1.0 exposes **45 operations across 45 paths**.
- All staff data endpoints require a JWT bearer access token.
- Kiosk flows require an `X-Kiosk-Token` obtained once at kiosk creation.
- Protected calls return `401 UNAUTHORIZED` without credentials. Write flows
  were verified from source and the automated test suite.
- The visitor report SQL Server `GROUP BY` bug is already fixed in the current
  source (`app/services/report_service.py`) and covered by a SQL Server
  integration test.
- **Rooms are now available**: `GET /api/v1/rooms`, `POST /api/v1/rooms`,
  `PATCH /api/v1/rooms/{room_id}`, `DELETE /api/v1/rooms/{room_id}`,
  `GET /api/v1/rooms/available`. Kiosks can be assigned to rooms via
  `room_id` FK.
- **Events reference rooms**: `events.room_id` (FK → rooms, nullable, SET NULL)
  and `events.external_event_id` (optional cross-system ID). Filtered unique
  index on `external_event_id` prevents duplicates when non-NULL.
- **Portal integration**: `external_room_id` and `external_event_id` are optional
  fields reserved for future company portal integration. See "Portal
  integration" section below.

### Authentication architecture for the frontend

| Concern | Decision |
|---|---|
| Staff login | `POST /api/v1/auth/login`; `username` accepts username or email |
| Token storage | Access token in memory; refresh token in the safest available store (the API returns tokens in the JSON body; it does not set cookies) |
| Attach auth | Axios/fetch interceptor adds `Authorization: Bearer <access_token>` |
| Refresh | On `401` with `INVALID_TOKEN`/expired, call `POST /auth/refresh` once, then retry the original request |
| Force logout | On refresh failure, `TOKEN_REVOKED`/`ACCOUNT_DISABLED`/`REFRESH_TOKEN_EXPIRED`/`REFRESH_TOKEN_REUSED`, clear state and route to login |
| Logout | `POST /api/v1/auth/logout` with the current access token; send `refresh_token` and `all_devices` as needed |
| Session bootstrap | `GET /auth/me` after refresh/page reload |
| Role gating | Derive UI visibility from `user.role`; the server still enforces permissions |
| Kiosk auth | Separate client/route; `X-Kiosk-Token` only, never staff JWTs |
| Idempotency | Send `Idempotency-Key` on attendance writes; reuse only for the identical payload |
| Portal sync | `external_room_id` and `external_event_id` are optional fields for future company portal integration; do not rely on them being populated |

Because tokens are returned in JSON (no `Set-Cookie`), the frontend must handle
XSS risk explicitly: avoid `localStorage` where possible, never log tokens, and
apply a strict CSP on the frontend host. Note the backend already sends
`Cache-Control: no-store` on API responses.

## Endpoint selection by frontend area

### Dashboard and statistics

| Need | Endpoint | Auth |
|---|---|---|
| KPI cards | `GET /api/v1/reports/dashboard` | Staff JWT, `report:read` |
| Daily trend | `GET /api/v1/reports/attendance/daily?date=YYYY-MM-DD` | Staff JWT, `report:read` |
| Monthly trend | `GET /api/v1/reports/attendance/monthly?year=&month=` | Staff JWT, `report:read` |
| Who is currently inside | `GET /api/v1/visits?status=CHECKED_IN` | Staff JWT, `visit:read` |
| Pending/waiting visitors | `GET /api/v1/visits?status=WAITING` | Staff JWT, `visit:read` |
| Recent attendance | `GET /api/v1/attendance?date_from=&date_to=` | Staff JWT, `attendance:read` |
| Rooms overview | `GET /api/v1/rooms?page=1&page_size=100&is_active=true` | `kiosk:read` or staff JWT |
| Currently inside (room-aware) | `GET /api/v1/rooms/available` | Kiosk token or staff JWT |

`reports/dashboard` already returns `visitors_currently_inside`,
`today_check_ins`, `pending_visits`, and `active_kiosks`, so
the dashboard can be built from one call plus optional drill-downs. Counts use
the `Asia/Jakarta` business day and exclude correction rows.

### Visitor management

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

### Visit management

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

Always send `Idempotency-Key` on retries. Reuse the same key only for the
identical payload and only within the same operation. Handle
`ALREADY_CHECKED_IN`, `ALREADY_CHECKED_OUT`, `NOT_CHECKED_IN`,
`BIOMETRIC_AUTHORIZATION_REQUIRED`,
`KIOSK_MISMATCH`, `ACTIVE_VISIT_EXISTS`, `DUPLICATE_ATTENDANCE`,
`IDEMPOTENCY_KEY_REUSED`, and `IDEMPOTENCY_KEY_CONFLICT` with specific UI messages.
A check-in can implicitly create a visit if the visitor has no active waiting visit.

### Attendance check-out

| Need | Endpoint | Auth |
|---|---|---|
| Manual check-out | `POST /api/v1/attendance/check-out` with `method: "MANUAL"` | Staff JWT or kiosk token |
| Face check-out | `POST /api/v1/attendance/check-out` with `method: "FACE"` | Staff JWT or kiosk token |

### Events management

| Need | Endpoint | Auth |
|---|---|---|
| Create event | `POST /api/v1/events` | Staff JWT, `event:manage` |
| List events | `GET /api/v1/events?page=&page_size=&search=&is_active=&include_deleted=` | Staff JWT, `event:read` |
| Get event | `GET /api/v1/events/{event_id}` | Staff JWT, `event:read` |
| Update event | `PATCH /api/v1/events/{event_id}` | Staff JWT, `event:manage` |
| Check-in to event | `POST /api/v1/attendance/check-in` with `method: "MANUAL"` or `method: "FACE"` | Staff JWT, `attendance:write`; or kiosk token |
| Available events today | `GET /api/v1/events/available` | Any auth (`allow_kiosk=True`) |

Event model now includes `room_id` (FK → rooms, nullable, SET NULL on delete)
and `external_event_id` (optional cross-system identification for future
company portal integration). Filtered unique index on `external_event_id`
prevents duplicates when non-NULL.

Recommended UX: the event detail page shows `room {id, name}` if the event
has a room assigned. If `external_event_id` is populated, show a note that
this event is synchronized from the company portal.

### Face recognition kiosk workflow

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

**Room-aware check-in:** The kiosk's assigned `room_id` determines which
event/room the visitor is checking into. If the kiosk has a `room_id`, the
`identify` flow will only match visitors whose face profile is associated with
an event in that room. If the kiosk has no `room_id`, the system falls back
to matching against events active today. The `available_events` endpoint
returns events that are active today and associated with the kiosk's room
(if any).

### Kiosk management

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

Kiosk room assignment: kiosks can be assigned to a `room_id` for server-side
room assignment during check-in/out. Each kiosk belongs to one room. If a
kiosk has no `room_id`, check-in defaults to events active today.

### Kiosk settings and device metadata

`GET /api/v1/kiosks/{kiosk_id}/settings` (staff `kiosk:manage`) returns the
persisted kiosk settings: `match_threshold`, `liveness_enabled`,
`auto_reset_seconds`. `PUT /api/v1/kiosks/{kiosk_id}/settings` (staff
`kiosk:manage`) updates only provided fields; `match_threshold` must be in
`(0, 1]`, `liveness_enabled` must be boolean, `auto_reset_seconds` must be an
integer in `[1, 3600]`. Kiosk responses also include nullable `device_type`
and the persisted settings. These settings are persisted only; the runtime
face recognition / liveness workflows still use global configuration.

### Reports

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

### Administration

| Area | Endpoints | Auth |
|---|---|---|
| Users | `GET/POST /api/v1/admin/users`, `PATCH /api/v1/admin/users/{user_id}` | `user:manage` |
| Audit logs | `GET /api/v1/admin/audit-logs` | `audit:read` |
| Consent/privacy | visitor consent endpoints | `privacy:manage` |
| Attendance correction | `POST /api/v1/admin/attendance/{id}/correct` | `attendance:correct` |

Only `SUPER_ADMIN` holds `user:manage` and `kiosk:manage`. Changing a user's
password, role, or active state revokes their sessions immediately.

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

### Data dependencies between modules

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
- `external_room_id` and `external_event_id` are optional fields reserved for
  future company portal integration; they do not affect internal backend
  behavior.

### Recommended consumption order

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
11. **Portal integration**: coordinate with company IT on `external_room_id`
    and `external_event_id` synchronization.

### Suggested polling

| View | Suggested interval | Endpoint |
|---|---|---|
| Dashboard counters | 15–30 s | `/reports/dashboard` |
| Currently inside | 15–30 s | `/visits?status=CHECKED_IN` |
| Attendance feed | 10–20 s | `/attendance?date_from=...` |
| Kiosk status | 30–60 s | `/kiosks` |
| Room status | 30–60 s | `/rooms` |

Stay below the global rate limit (300 requests / 60 s per IP + path; login is
10 / 60 s). On `429`, honor the `Retry-After` header. Pause polling when the
tab is hidden.

### Portal integration

The company portal is intended to be the source of truth for room and approved
meeting data. The intended data relationships are:

- `rooms.external_room_id`: external room identifier from the company portal.
  Optional field; may be null if not yet synchronized.
- `events.external_event_id`: external meeting/acara identifier from the company
  portal. Optional field; may be null if not yet synchronized.
- `events.room_id`: local relationship to the corresponding room. Links the
  event to a room in the internal backend.

**Important:** The company portal API is still under development. Therefore:

- **Do not** invent external API endpoints, payloads, authentication, or
  synchronization mechanisms.
- **Do not** document portal integration as an already implemented feature.
- **Do** clearly mark `external_room_id` and `external_event_id` as optional
  fields that may be null.
- **Coordinate with company IT** for portal integration details and timeline.
- The frontend should handle `null` values for `external_room_id` and
  `external_event_id` gracefully (e.g., show "Not synchronized" or omit the
  field from UI when null).
- Port synchronization logic will be added in a future integration effort.

## Current backend limitations and gaps

These are not present in the backend today. Do not build UI that assumes them.

1. **Seed/admin bootstrap in UI** — no public signup or first-admin endpoint.
   Provision the first SUPER_ADMIN out of band (`scripts/create_superadmin.py`).
2. **Consent grant endpoint** — consent is only recorded as part of
   `POST /face/enroll`. There is no standalone "record privacy notice" call.
3. **Consent history pagination/filtering** — `GET /visitors/{id}/consents`
   returns all records with no pagination.
4. **Face profile list/detail by visitor** — only `has_active_face_profile` and
   `photo_url` are exposed; the only profile endpoint is deletion.
5. **Kiosk token rotation** — no rotate/regenerate/revoke-token endpoint. A lost
   token currently requires disabling the kiosk.
6. **User deletion** — only deactivation via `PATCH /admin/users/{id}`.
7. **Self-service profile/password change** — no `/auth/me` update or
   change-password endpoint; admins use `PATCH /admin/users/{id}`.
8. **Room/event/kiosk seeding** — no endpoint to pre-populate rooms or assign
   kiosks to rooms; database must be seeded out of band.
9. **External identifier validation** — `external_room_id` and `external_event_id`
   are optional on create; the frontend should not assume they are always
   populated. These are reserved for future company portal integration.
10. **Room capacity tracking** — rooms have no capacity field or enforcement.
11. **Real-time updates** — no WebSocket/SSE; polling only.
12. **Visitor photo/avatar** — no image URL or thumbnail field; embeddings are
    never exposed.
13. **Bulk visitor import/export** — only report export exists.
14. **Audit log export** — not available.
15. **System settings / policy management** — no endpoint for thresholds,
    retention, or consent policy text.
16. **Notifications** — no email/SMS/notification endpoints.
17. **Report filters by kiosk** — reports accept date/year/
    month/search/limit only.
18. **Dashboard time range parameter** — the dashboard is fixed to "today".
19. **Kiosk heartbeat endpoint** — `last_seen_at` is updated implicitly on
    authenticated kiosk calls; there is no explicit heartbeat.
20. **Attendance correction of event type** — append-only timestamp corrections
    only (`UNSUPPORTED_CORRECTION`).
21. **Cross-room rules** — no restrictions on which room a visitor can check
    into, or guest restrictions per room.

## Verified vs unverified in this task

- Verified live: `/health`, `/ready`, `/openapi.json` (45 operations / 45
  paths), `/docs`, CORS preflight, 401/404/422 envelopes.
- Verified from source and tests: all endpoint contracts, RBAC, error codes,
  reporting behavior, and the SQL Server schema structure.
- Not verified live: authenticated reads/writes and any mutation, because no
  credentials were used and destructive operations are out of scope.
- **Portal integration**: The company portal API is under development. The
  `external_room_id` and `external_event_id` fields are reserved for future
  integration. Do not build frontend logic that assumes these fields are always
  populated. Coordinate with company IT for integration details.

> **Frontend guidance:** The company portal is the source of truth for room and
> approved meeting data. The fields `rooms.external_room_id` and
> `events.external_event_id` are reserved for future portal integration. The
> frontend should not assume these fields are always populated. Coordinate with
> company IT for portal integration details and timeline.
