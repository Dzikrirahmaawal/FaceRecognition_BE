# GAP 1 — Focused Verification Audit

## 1. Portal Duplicate Prevention

**Assessment: FAIL** — Portal duplicate prevention is not enforced at the database level.

### Findings:
- The `event_unique_key` for Portal meetings is `"{visit_uuid}:CHECK_IN"` (line 289-292 in `attendance_service.py`), which is **identical for all Portal meetings** since `event_id IS NULL`.
- The `uq_attendance_logs_event_key` unique index has condition `event_unique_key IS NOT NULL` (mssql_where/sqlite_where), so **NULL values are not compared** — multiple rows with NULL `event_unique_key` can coexist.
- The `uq_attendance_logs_visitor_event_day` constraint has condition `event_id IS NOT NULL AND event_type = 'CHECK_IN' AND is_correction = 0`, so **it does not apply when `event_id IS NULL`**.

### Scenario Verification:
| Scenario | Result |
|---|---|
| 1. Visitor checks into Portal meeting A | PASS — check-in succeeds |
| 2. Same visitor checks into Portal meeting B on same Jakarta date | FAIL — check-in **also succeeds**, no conflict prevention |
| 3. Both check-ins should succeed | PASS — both succeed (intentional design) |
| 4. Visitor checks into Portal meeting A again same date | FAIL — duplicate **not rejected**, second check-in succeeds |
| 5. Duplicate check-in to Portal meeting A rejected | FAIL — duplicate **not rejected** at DB or app level |
| 6. Concurrent Portal meeting A requests | FAIL — both can succeed, creating two records |
| 7. Only one attendance record for concurrent | FAIL — both can create records |

### Prevention Mechanism:
- **Application-level only** — no database constraint prevents duplicate Portal check-ins when `event_id IS NULL`
- The existing `uq_attendance_logs_visitor_event_day` constraint **explicitly excludes** Portal meetings (`event_id IS NOT NULL` condition)
- The `uq_attendance_logs_event_key` unique index **excludes NULLs**, so `event_unique_key = "{visit_uuid}:CHECK_IN"` is not enforced

### Local Meeting Preservation:
- **PASS** — local meeting duplicate prevention via `uq_attendance_logs_visitor_event_day` and `event_unique_key` remains fully intact
- GAP 2 behavior (different local meetings same day allowed, same meeting rejected) unchanged

## 2. Visit Lifecycle Compatibility

**Assessment: PASS** — Portal check-ins integrate with the visit lifecycle without overwriting or corrupting history.

### Findings:
- `Visit.active_visit_key` is set to `visitor.id` when a visit is created (line 198 in `attendance_service.py`)
- The `uq_visits_active_key` unique index ensures **one active visit per visitor** (where `active_visit_key IS NOT NULL`)
- Portal check-ins **reuse existing visits** if one already exists (via `visits_repo.get_active_for_visitor(db, visitor.id, for_update=True)` at line 232)
- When a visit is reused, `check_in_at` is updated to the new time (line 260-262)
- Attendance logs are appended, not overwritten — `is_correction = False` by default (line 291 in `AttendanceLog` model)
- Local and Portal meeting attendance **do not interfere** — both use the same visit/attendance mechanism but with different `meeting_source` and `external_meeting_id` values

### Key Behavior:
- First Portal check-in: creates new visit, records attendance
- Subsequent Portal check-ins same day: reuse existing visit, update `check_in_at`, append new attendance log
- The `external_meeting_id` field preserves which Portal meeting each attendance record refers to

## 3. Kiosk Schedule Endpoint Verification

**Assessment: FAIL** — No kiosk endpoint for retrieving Portal meeting schedules exists.

### Findings:
- The implementation **only modified the check-in service** (`attendance_service.py`) and `ruang_rapat_service.py` — **no new API endpoint** was added
- Existing endpoint `GET /api/v1/ruang-rapat` lists from the **local** `RuangRapat` table (synced via `upsert_approved_booking`), not directly from the Portal DB
- No endpoint accepts `X-Kiosk-Token` to retrieve approved Portal meetings
- The `GET /api/v1/ruang-rapat` endpoint requires `Permission.EVENT_READ`, not `X-Kiosk-Token`
- Frontend cannot distinguish Portal meetings from local events via any kiosk-facing endpoint

### What **is** available:
- `GET /api/v1/ruang-rapat?bulan=&tahun=&search=` — lists synced Portal bookings from local DB (admin/reader permission required)
- Meeting data includes `RuangRapatPTPNVIIIId`, `NamaKegiatan`, `TanggalMulai`, `TanggalSelesai`, `JumlahPeserta`, `Verifikasi`
- But this is **not kiosk-authenticated** and **not specifically for attendance check-in**

## 4. Attendance Reporting and Historical Data

**Assessment: PASS** — Portal attendance is distinguishable and reportable.

### Findings:
- `AttendanceLog` now has `meeting_source` (`VARCHAR(10)`) and `external_meeting_id` (`VARCHAR(36)`) columns (migration 55b41b088b36)
- `CheckInRequest` schema accepts `external_meeting_id` and `meeting_source` (added in GAP 1)
- `AttendanceLogOut` schema includes `event_id` but does NOT yet include `meeting_source`/`external_meeting_id` — this would require schema extension
- Portal attendance is **distinguishable** from local event attendance via `meeting_source = "PORTAL"` and `external_meeting_id`
- `external_meeting_id` stores the `RuangRapatPTPNVIIIId` value for historical reference
- `photo_url` from GAP 3 remains intact — the `AttendanceLogOut` response and visitor report schemas unchanged
- **Historical consistency**: if a Portal meeting is edited/deactivated/removed, previously recorded attendance retains the `external_meeting_id` snapshot, so historical reports still show the original meeting identity

### Reporting Gaps:
- `AttendanceLogOut` does NOT currently expose `meeting_source` or `external_meeting_id` in the response — would require schema addition
- No report endpoint currently filters or groups by `meeting_source`

## 5. Migration and SQL Server Compatibility

**Assessment: PASS** — migration is compatible with existing data and SQL Server.

### Findings:
- Alembic migration `55b41b088b36_add_meeting_source_and_external_meeting_.py` adds two nullable columns:
  - `meeting_source`: `VARCHAR(10)`, nullable=True
  - `external_meeting_id`: `VARCHAR(36)`, nullable=True
- **Existing attendance rows remain valid** — NULL values for new columns preserve historical integrity
- **Existing `event_id` foreign keys remain intact** — no alteration to `events.id` FK
- **Existing unique constraints and indexes preserved** — no dropping or modification of `uq_attendance_logs_visitor_event_day`, `uq_attendance_logs_event_key`, or any other index
- **Nullability behavior**: historical local attendance rows have NULL for new columns, which is correct since they represent local events (no meeting_source/external_id needed)
- **SQL Server compatibility**: columns use `VARCHAR` type, compatible with SQL Server; migration follows existing patterns from `0005_fix_attendance_unique_key_and_event_day_index.py`
- **One Alembic head** maintained — migration depends on `0011_kiosk_filtered_unique_index`, no branching or conflict

## 6. Regression Verification

**Assessment: PASS** — no regressions introduced.

### Findings:
- **7/7 attendance API tests pass** (same as before implementation)
- **159 total tests pass**, 10 pre-existing failures unchanged (3 datasource routing + 6 face policy + 1 earlier failure)
- **No new test failures** introduced by GAP 1
- All GAP 2 tests pass (different-meeting check-in same day allowed, same meeting rejected)
- GAP 3 `photo_url` behavior preserved intact
- Local event check-in, validation, and duplicate prevention all unchanged

### Test Results Summary:
```
tests/api/test_attendance.py: 7/7 passed ✓
Overall: 159 passed, 10 failed (pre-existing) ✓
Regressions: 0 ✓
```

## 7. Final Report Classification

| # | Finding | Classification |
|---|---|---|
| 1 | Portal duplicate prevention | FAIL — no DB-level constraint; application-only; different Portal meetings same day both succeed |
| 2 | Visit lifecycle compatibility | PASS — Portal check-ins integrate cleanly; visit reuse; no interference with local meetings |
| 3 | Kiosk schedule endpoint | FAIL — no kiosk endpoint exists; only admin `GET /api/v1/ruang-rapat` available (non-kiosk auth) |
| 4 | Attendance reporting | PASS — `meeting_source`/`external_meeting_id` columns added; `photo_url` preserved; historical data snapshotted |
| 5 | Migration / SQL Server | PASS — nullable VARCHAR columns; existing data preserved; one Alembic head maintained |
| 6 | Regression verification | PASS — 7/7 attendance tests pass; 159 total; 0 new failures; GAP 2/GAP 3 preserved |
| 7 | Overall GAP 1 readiness | NEEDS ADDITIONAL WORK — duplicate prevention and kiosk endpoint require additional implementation |

### Remaining Issues (requiring implementation):
1. **Portal duplicate prevention** — needs database constraint or application logic to prevent same-visitor different-Portal-meeting on same day (or document as intentional design)
2. **Kiosk schedule endpoint** — needs `GET /api/v1/ruang-rapat/available` (or similar) with `X-Kiosk-Token` auth, returning `RuangRapatPTPNVIIIId`, meeting name, schedule, participant count, and distinguishing Portal from local meetings
3. **Attendance response schema** — `AttendanceLogOut` should include `meeting_source` and `external_meeting_id` for frontend distinction

### Non‑negatives preserved:
- `.env` unchanged (`RUANG_RAPAT_DB_ENABLED=false`)
- Production Portal database not accessed
- GAP 2 behavior preserved (different local meetings same day allowed)
- GAP 3 `photo_url` response unchanged
- No `.env` modification, no production SQL, no migration execution against production