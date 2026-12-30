from __future__ import annotations

from tests.helpers import enroll_visitor, make_face_image
from app.models.visit import Visit
from app.models.attendance import AttendanceEventType


async def _manual_visitor(client, admin_headers) -> dict:
    response = await client.post(
        "/api/v1/visitors",
        headers=admin_headers,
        json={"full_name": "Manual Visitor", "phone_number": "081299999999"},
    )
    assert response.status_code == 201, response.text
    return response.json()["data"]


async def test_check_in_and_duplicates(client, staff_headers):
    enrolled = await enroll_visitor(client, staff_headers, seed=21)
    visitor_id = enrolled["visitor"]["id"]

    check_in = await client.post(
        "/api/v1/attendance/check-in",
        headers=staff_headers,
        json={"visitor_id": visitor_id, "method": "FACE", "confidence_score": 0.93},
    )
    assert check_in.status_code == 201, check_in.text
    data = check_in.json()["data"]
    assert data["event_type"] == "CHECK_IN"
    assert data["visit_status"] == "CHECKED_IN"

    duplicate_in = await client.post(
        "/api/v1/attendance/check-in",
        headers=staff_headers,
        json={"visitor_id": visitor_id, "method": "FACE"},
    )
    assert duplicate_in.status_code == 409
    assert duplicate_in.json()["error_code"] == "ALREADY_CHECKED_IN"


async def test_manual_non_biometric_fallback(client, admin_headers, staff_headers):
    visitor = await _manual_visitor(client, admin_headers)
    response = await client.post(
        "/api/v1/attendance/check-in",
        headers=staff_headers,
        json={"visitor_id": visitor["id"], "method": "MANUAL"},
    )
    assert response.status_code == 201





async def test_idempotent_check_in(client, staff_headers):
    enrolled = await enroll_visitor(client, staff_headers, seed=33)
    visitor_id = enrolled["visitor"]["id"]
    headers = {**staff_headers, "Idempotency-Key": "checkin-key-001"}
    body = {"visitor_id": visitor_id, "method": "FACE"}

    first = await client.post("/api/v1/attendance/check-in", headers=headers, json=body)
    second = await client.post("/api/v1/attendance/check-in", headers=headers, json=body)
    assert first.status_code == 201
    assert second.status_code == 201
    assert first.json()["data"]["attendance_id"] == second.json()["data"]["attendance_id"]

    conflict = await client.post(
        "/api/v1/attendance/check-in",
        headers={**staff_headers, "Idempotency-Key": "checkin-key-001"},
        json={"visitor_id": visitor_id, "method": "MANUAL"},
    )
    assert conflict.status_code == 409
    assert conflict.json()["error_code"] == "IDEMPOTENCY_KEY_REUSED"


async def test_consent_withdrawal_blocks_biometric_attendance(client, staff_headers, admin_headers):
    enrolled = await enroll_visitor(client, staff_headers, seed=55)
    visitor_id = enrolled["visitor"]["id"]

    withdraw = await client.post(
        f"/api/v1/visitors/{visitor_id}/biometric/withdraw",
        headers=admin_headers,
        json={"reason": "Visitor requested withdrawal", "policy_version": "1.1"},
    )
    assert withdraw.status_code == 200

    identify = await client.post(
        "/api/v1/face/identify",
        headers=staff_headers,
        files={"image": ("face.png", make_face_image(55), "image/png")},
    )
    assert identify.status_code == 200
    assert identify.json()["data"]["match_status"] == "UNKNOWN"

    blocked = await client.post(
        "/api/v1/attendance/check-in",
        headers=staff_headers,
        json={"visitor_id": visitor_id, "method": "FACE"},
    )
    assert blocked.status_code == 403
    assert blocked.json()["error_code"] == "BIOMETRIC_AUTHORIZATION_REQUIRED"

    manual = await client.post(
        "/api/v1/attendance/check-in",
        headers=staff_headers,
        json={"visitor_id": visitor_id, "method": "MANUAL"},
    )
    assert manual.status_code == 201


async def test_biometric_deletion_retains_attendance_history(client, staff_headers, admin_headers):
    enrolled = await enroll_visitor(client, staff_headers, seed=61)
    visitor_id = enrolled["visitor"]["id"]
    await client.post(
        "/api/v1/attendance/check-in",
        headers=staff_headers,
        json={"visitor_id": visitor_id, "method": "FACE"},
    )
    deleted = await client.request(
        "DELETE",
        f"/api/v1/visitors/{visitor_id}/biometric",
        headers=admin_headers,
        json={"reason": "Retention deletion request", "delete_face_profiles": True},
    )
    assert deleted.status_code == 200
    history = await client.get(f"/api/v1/attendance?visitor_id={visitor_id}", headers=admin_headers)
    assert history.status_code == 200
    assert history.json()["meta"]["total"] == 1


async def test_unknown_visitor_and_unauthorized_kiosk(client, admin_headers):
    missing = await client.post(
        "/api/v1/attendance/check-in",
        headers=admin_headers,
        json={"visitor_id": "00000000-0000-0000-0000-000000000000", "method": "MANUAL"},
    )
    assert missing.status_code == 404

    unauthorized = await client.post(
        "/api/v1/attendance/check-in",
        headers={"X-Kiosk-Token": "nope"},
        json={"visitor_id": "00000000-0000-0000-0000-000000000000", "method": "MANUAL"},
    )
    assert unauthorized.status_code == 401





async def test_attendance_correction_is_append_only(client, staff_headers, admin_headers):
    enrolled = await enroll_visitor(client, staff_headers, seed=71)
    visitor_id = enrolled["visitor"]["id"]
    check_in = await client.post(
        "/api/v1/attendance/check-in",
        headers=staff_headers,
        json={"visitor_id": visitor_id, "method": "FACE"},
    )
    attendance_id = check_in.json()["data"]["attendance_id"]
    correction = await client.post(
        f"/api/v1/admin/attendance/{attendance_id}/correct",
        headers=admin_headers,
        json={
            "corrected_event_type": "CHECK_IN",
            "corrected_timestamp": "2026-01-01T08:00:00Z",
            "reason": "Clock was wrong",
        },
    )
    assert correction.status_code == 200, correction.text
    assert correction.json()["data"]["is_correction"] is True
    assert correction.json()["data"]["correction_of_id"] == attendance_id

    listed = await client.get(f"/api/v1/attendance?visitor_id={visitor_id}", headers=admin_headers)
    assert listed.json()["meta"]["total"] == 2


async def _create_event(client, admin_headers, *, name="Event A", starts_at="2026-11-25T01:00:00Z", ends_at="2026-11-25T10:00:00Z"):
    response = await client.post(
        "/api/v1/events",
        headers=admin_headers,
        json={
            "name": name,
            "description": "Test event",
            "location": "Lobby",
            "starts_at": starts_at,
            "ends_at": ends_at,
        },
    )
    assert response.status_code == 201, response.text
    return response.json()["data"]
# --- New Test 8: Duplicate check-in into the same event ---
async def test_duplicate_check_in_same_event(client, staff_headers, db):
    from app.models.event import Event
    from app.models.kiosk import Kiosk
    from datetime import datetime, timedelta, date
    import uuid

    today = date.today()
    fixed_room_id = uuid.UUID("11111111-1111-1111-1111-111111111111")
    kiosk = Kiosk(
        kiosk_code="TEST-KIOSK-01",
        device_name="Test Kiosk",
        location="Test Location",
        device_token_hash="a" * 64,
        room_id=fixed_room_id,
        is_active=True,
    )
    db.add(kiosk)
    db.commit()
    db.refresh(kiosk)
    event = Event(
        name="Test Event",
        description="Test event for duplicate check-in",
        location="Test Room",
        room_id=fixed_room_id,
        starts_at=datetime.combine(today, datetime.min.time()) + timedelta(hours=9),
        ends_at=datetime.combine(today, datetime.min.time()) + timedelta(hours=11),
    )
    db.add(event)
    db.commit()
    db.refresh(event)
    enrolled = await enroll_visitor(client, staff_headers, seed=71)
    visitor_id = enrolled["visitor"]["id"]
    check_in = await client.post(
        "/api/v1/attendance/check-in",
        headers=staff_headers,
        json={"visitor_id": visitor_id, "method": "FACE", "confidence_score": 0.93, "event_id": str(event.id), "kiosk_id": str(kiosk.id)},
    )
    assert check_in.status_code == 201, check_in.text
    data = check_in.json()["data"]
    assert data["event_type"] == "CHECK_IN"
    assert data["event_id"] == str(event.id)
    duplicate = await client.post(
        "/api/v1/attendance/check-in",
        headers=staff_headers,
        json={"visitor_id": visitor_id, "method": "FACE", "confidence_score": 0.93, "event_id": str(event.id), "kiosk_id": str(kiosk.id)},
    )
    assert duplicate.status_code == 409, duplicate.text
    assert duplicate.json()["error_code"] == "ALREADY_CHECKED_IN_EVENT"


# --- New Test 9: Check-in to different event when already checked in ---
async def test_check_in_different_event_when_already_checked_in(client, staff_headers, db):
    from app.models.event import Event
    from app.models.kiosk import Kiosk
    from datetime import datetime, timedelta, date
    import uuid

    today = date.today()
    fixed_room_id = uuid.UUID("22222222-2222-2222-2222-222222222222")
    kiosk = Kiosk(
        kiosk_code="TEST-KIOSK-02",
        device_name="Test Kiosk",
        location="Test Location",
        device_token_hash="b" * 64,
        room_id=fixed_room_id,
        is_active=True,
    )
    db.add(kiosk)
    db.commit()
    db.refresh(kiosk)
    event_a = Event(
        name="Test Event A",
        description="Test event A",
        location="Test Room A",
        room_id=fixed_room_id,
        starts_at=datetime.combine(today, datetime.min.time()) + timedelta(hours=9),
        ends_at=datetime.combine(today, datetime.min.time()) + timedelta(hours=11),
    )
    event_b = Event(
        name="Test Event B",
        description="Test event B",
        location="Test Room B",
        room_id=fixed_room_id,
        starts_at=datetime.combine(today, datetime.min.time()) + timedelta(hours=9),
        ends_at=datetime.combine(today, datetime.min.time()) + timedelta(hours=11),
    )
    db.add_all([event_a, event_b])
    db.commit()
    enrolled = await enroll_visitor(client, staff_headers, seed=72)
    visitor_id = enrolled["visitor"]["id"]
    check_in_a = await client.post(
        "/api/v1/attendance/check-in",
        headers=staff_headers,
        json={"visitor_id": visitor_id, "method": "FACE", "confidence_score": 0.93, "event_id": str(event_a.id), "kiosk_id": str(kiosk.id)},
    )
    assert check_in_a.status_code == 201, check_in_a.text
    check_in_b = await client.post(
        "/api/v1/attendance/check-in",
        headers=staff_headers,
        json={"visitor_id": visitor_id, "method": "FACE", "confidence_score": 0.93, "event_id": str(event_b.id), "kiosk_id": str(kiosk.id)},
    )
    assert check_in_b.status_code == 201, check_in_b.text
    data = check_in_b.json()["data"]
    assert data["event_id"] == str(event_b.id)


# --- New Test 10: Re-checking in after check-out ---
async def test_re_check_in_after_check_out(client, staff_headers, db):
    from app.models.event import Event
    from app.models.kiosk import Kiosk
    from datetime import datetime, timedelta, date
    from app.models.visit import VisitStatus
    from app.models.attendance import AttendanceLog
    import uuid

    today = date.today()
    fixed_room_id = uuid.UUID("44444444-4444-4444-4444-444444444444")
    kiosk = Kiosk(
        kiosk_code="TEST-KIOSK-03",
        device_name="Test Kiosk",
        location="Test Location",
        device_token_hash="c" * 64,
        room_id=fixed_room_id,
        is_active=True,
    )
    db.add(kiosk)
    db.commit()
    db.refresh(kiosk)
    event = Event(
        name="Test Event",
        description="Test event for re-check-in",
        location="Test Room",
        room_id=fixed_room_id,
        starts_at=datetime.combine(today, datetime.min.time()) + timedelta(hours=9),
        ends_at=datetime.combine(today, datetime.min.time()) + timedelta(hours=11),
    )
    db.add(event)
    db.commit()
    db.refresh(event)
    enrolled = await enroll_visitor(client, staff_headers, seed=73)
    visitor_id = enrolled["visitor"]["id"]
    check_in = await client.post(
        "/api/v1/attendance/check-in",
        headers=staff_headers,
        json={"visitor_id": visitor_id, "method": "FACE", "confidence_score": 0.93, "event_id": str(event.id), "kiosk_id": str(kiosk.id)},
    )
    assert check_in.status_code == 201, check_in.text
    from app.models.visit import VisitStatus
    visit = db.query(Visit).filter(Visit.visitor_id == visitor_id).first()
    assert visit is not None
    assert visit.visit_status == VisitStatus.CHECKED_IN
    from app.models.attendance import AttendanceLog
    log = db.query(AttendanceLog).filter(
        AttendanceLog.visit_id == visit.id,
        AttendanceLog.event_type == AttendanceEventType.CHECK_IN,
        AttendanceLog.is_correction == False,
    ).first()
    assert log is not None
    visit.visit_status = VisitStatus.CHECKED_OUT
    visit.active_visit_key = None
    log.event_type = AttendanceEventType.CHECK_OUT
    log.event_timestamp = datetime.now()
    db.commit()
    re_check_in = await client.post(
        "/api/v1/attendance/check-in",
        headers=staff_headers,
        json={"visitor_id": visitor_id, "method": "FACE", "confidence_score": 0.93, "event_id": str(event.id), "kiosk_id": str(kiosk.id)},
    )
    assert re_check_in.status_code == 201, re_check_in.text
    data = re_check_in.json()["data"]
    assert data["visit_status"] == "CHECKED_IN"
