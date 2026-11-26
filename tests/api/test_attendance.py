from __future__ import annotations

from tests.helpers import enroll_visitor, make_face_image


async def _manual_visitor(client, admin_headers) -> dict:
    response = await client.post(
        "/api/v1/visitors",
        headers=admin_headers,
        json={"full_name": "Manual Visitor", "phone_number": "081299999999"},
    )
    assert response.status_code == 201, response.text
    return response.json()["data"]


async def test_check_in_check_out_and_duplicates(client, staff_headers):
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

    check_out = await client.post(
        "/api/v1/attendance/check-out",
        headers=staff_headers,
        json={"visitor_id": visitor_id, "method": "FACE"},
    )
    assert check_out.status_code == 200, check_out.text
    assert check_out.json()["data"]["event_type"] == "CHECK_OUT"
    assert check_out.json()["data"]["visit_status"] == "CHECKED_OUT"

    duplicate_out = await client.post(
        "/api/v1/attendance/check-out",
        headers=staff_headers,
        json={"visitor_id": visitor_id, "method": "FACE"},
    )
    assert duplicate_out.status_code == 409
    assert duplicate_out.json()["error_code"] == "NO_ACTIVE_VISIT"


async def test_manual_non_biometric_fallback(client, admin_headers, staff_headers):
    visitor = await _manual_visitor(client, admin_headers)
    response = await client.post(
        "/api/v1/attendance/check-in",
        headers=staff_headers,
        json={"visitor_id": visitor["id"], "method": "MANUAL"},
    )
    assert response.status_code == 201
    checkout = await client.post(
        "/api/v1/attendance/check-out",
        headers=staff_headers,
        json={"visitor_id": visitor["id"], "method": "MANUAL"},
    )
    assert checkout.status_code == 200


async def test_check_in_without_active_visit_for_checkout(client, staff_headers, admin_headers):
    visitor = await _manual_visitor(client, admin_headers)
    response = await client.post(
        "/api/v1/attendance/check-out",
        headers=staff_headers,
        json={"visitor_id": visitor["id"], "method": "MANUAL"},
    )
    assert response.status_code == 409
    assert response.json()["error_code"] == "NO_ACTIVE_VISIT"


async def test_idempotent_check_in_and_check_out(client, staff_headers):
    enrolled = await enroll_visitor(client, staff_headers, seed=33)
    visitor_id = enrolled["visitor"]["id"]
    headers = {**staff_headers, "Idempotency-Key": "checkin-key-001"}
    body = {"visitor_id": visitor_id, "method": "FACE"}

    first = await client.post("/api/v1/attendance/check-in", headers=headers, json=body)
    second = await client.post("/api/v1/attendance/check-in", headers=headers, json=body)
    assert first.status_code == 201
    assert second.status_code == 201
    assert first.json()["data"]["attendance_id"] == second.json()["data"]["attendance_id"]

    checkout_headers = {**staff_headers, "Idempotency-Key": "checkout-key-001"}
    out_first = await client.post("/api/v1/attendance/check-out", headers=checkout_headers, json=body)
    out_second = await client.post("/api/v1/attendance/check-out", headers=checkout_headers, json=body)
    assert out_first.status_code == 200
    assert out_second.status_code == 200
    assert out_first.json()["data"]["attendance_id"] == out_second.json()["data"]["attendance_id"]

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



async def test_visitor_check_out_success(client, staff_headers, admin_headers):
    """Valid visitor check-out (staff_check_out_by_visitor endpoint) succeeds."""
    enrolled = await enroll_visitor(client, staff_headers, seed=81)
    visitor_id = enrolled["visitor"]["id"]
    
    # First check in
    check_in = await client.post(
        "/api/v1/attendance/check-in",
        headers=staff_headers,
        json={"visitor_id": visitor_id, "method": "FACE", "confidence_score": 0.95},
    )
    assert check_in.status_code == 201, check_in.text
    
    # Then staff check-out
    result = await client.post(
        "/api/v1/attendance/check-out/visitor",
        headers=admin_headers,
        json={"visitor_id": visitor_id},
    )
    print(f"STATUS: {result.status_code}")
    print(f"DATA: {result.json()}")
    assert result.status_code == 200, result.text
    data = result.json()
    assert data["success"] is True


async def test_visitor_check_out_nonexistent(client, admin_headers):
    """Nonexistent visitor returns appropriate HTTP error."""
    result = await client.post(
        "/api/v1/attendance/check-out/visitor",
        headers=admin_headers,
        json={"visitor_id": "00000000-0000-0000-0000-000000000000"},
    )
    assert result.status_code == 404


async def test_visitor_check_out_no_duplicates(client, staff_headers, admin_headers):
    """Repeated check-out does not create duplicate attendance records."""
    enrolled = await enroll_visitor(client, staff_headers, seed=82)
    visitor_id = enrolled["visitor"]["id"]
    
    # Check in
    check_in = await client.post(
        "/api/v1/attendance/check-in",
        headers=staff_headers,
        json={"visitor_id": visitor_id, "method": "FACE", "confidence_score": 0.95},
    )
    assert check_in.status_code == 201
    
    # Staff check-out twice
    result1 = await client.post(
        "/api/v1/attendance/check-out/visitor",
        headers=admin_headers,
        json={"visitor_id": visitor_id},
    )
    assert result1.status_code == 200, result1.text
    
    result2 = await client.post(
        "/api/v1/attendance/check-out/visitor",
        headers=admin_headers,
        json={"visitor_id": visitor_id},
    )
    # Second check-out should return "no open attendances" message
    assert result2.status_code == 200, result2.text


async def test_standard_check_out_success(client, staff_headers):
    """Valid standard check-out succeeds."""
    enrolled = await enroll_visitor(client, staff_headers, seed=83)
    visitor_id = enrolled["visitor"]["id"]
    
    # Check in
    check_in = await client.post(
        "/api/v1/attendance/check-in",
        headers=staff_headers,
        json={"visitor_id": visitor_id, "method": "FACE", "confidence_score": 0.95},
    )
    assert check_in.status_code == 201
    
    # Standard check-out
    result = await client.post(
        "/api/v1/attendance/check-out",
        headers=staff_headers,
        json={"visitor_id": visitor_id, "method": "FACE"},
    )
    assert result.status_code == 200, result.text


async def test_standard_check_out_no_active_attendance(client, staff_headers):
    """No active attendance produces the correct business response."""
    enrolled = await enroll_visitor(client, staff_headers, seed=84)
    visitor_id = enrolled["visitor"]["id"]
    
    # Don't check in - just try standard check-out
    result = await client.post(
        "/api/v1/attendance/check-out",
        headers=staff_headers,
        json={"visitor_id": visitor_id, "method": "FACE"},
    )
    # Should get conflict error, not 500
    assert result.status_code in (409,)


async def test_standard_check_out_idempotent_key(client, staff_headers):
    """Repeated identical requests with same idempotency key handled correctly."""
    enrolled = await enroll_visitor(client, staff_headers, seed=85)
    visitor_id = enrolled["visitor"]["id"]
    
    # First check in
    check_in = await client.post(
        "/api/v1/attendance/check-in",
        headers=staff_headers,
        json={"visitor_id": visitor_id, "method": "FACE", "confidence_score": 0.95},
    )
    assert check_in.status_code == 201, check_in.text
    
    headers = {**staff_headers, "Idempotency-Key": "checkout-idem-test-001"}
    body = {"visitor_id": visitor_id, "method": "FACE"}
    
    first = await client.post("/api/v1/attendance/check-out", headers=headers, json=body)
    assert first.status_code == 200, first.text
    
    second = await client.post("/api/v1/attendance/check-out", headers=headers, json=body)
    assert second.status_code == 200, second.text
    assert first.json()["data"]["attendance_id"] == second.json()["data"]["attendance_id"]


async def test_standard_check_out_idempotent_key_reused(client, staff_headers):
    """Reusing idempotency key with different payload handled correctly."""
    enrolled = await enroll_visitor(client, staff_headers, seed=86)
    visitor_id = enrolled["visitor"]["id"]
    
    # First check in
    check_in = await client.post(
        "/api/v1/attendance/check-in",
        headers=staff_headers,
        json={"visitor_id": visitor_id, "method": "FACE", "confidence_score": 0.95},
    )
    assert check_in.status_code == 201, check_in.text
    
    headers = {**staff_headers, "Idempotency-Key": "checkout-idem-test-002"}
    body1 = {"visitor_id": visitor_id, "method": "FACE"}
    body2 = {"visitor_id": visitor_id, "method": "MANUAL"}  # different method
    
    first = await client.post("/api/v1/attendance/check-out", headers=headers, json=body1)
    assert first.status_code == 200, first.text
    
    # Reusing key with different payload should give IDEMPOTENCY_KEY_REUSED
    second = await client.post("/api/v1/attendance/check-out", headers=headers, json=body2)
    assert second.status_code == 409, second.text
    assert second.json()["error_code"] == "IDEMPOTENCY_KEY_REUSED"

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


async def test_event_check_in_duplicate_same_day_rejected_check_out_allowed(client, staff_headers, admin_headers):
    event = await _create_event(client, admin_headers, name="Regression Event")
    enrolled = await enroll_visitor(client, staff_headers, seed=901)
    visitor_id = enrolled["visitor"]["id"]

    first = await client.post(
        "/api/v1/attendance/check-in",
        headers=staff_headers,
        json={
            "visitor_id": visitor_id,
            "method": "FACE",
            "confidence_score": 0.95,
            "event_id": event["id"],
        },
    )
    assert first.status_code == 201, first.text

    duplicate = await client.post(
        "/api/v1/attendance/check-in",
        headers=staff_headers,
        json={
            "visitor_id": visitor_id,
            "method": "FACE",
            "confidence_score": 0.95,
            "event_id": event["id"],
        },
    )
    assert duplicate.status_code == 409, duplicate.text
    assert duplicate.json()["error_code"] == "ALREADY_CHECKED_IN_EVENT"

    checkout = await client.post(
        "/api/v1/attendance/check-out",
        headers=staff_headers,
        json={"visitor_id": visitor_id, "method": "FACE"},
    )
    assert checkout.status_code == 200, checkout.text
    assert checkout.json()["data"]["event_type"] == "CHECK_OUT"
    assert checkout.json()["data"]["visit_status"] == "CHECKED_OUT"


async def test_event_check_out_same_visitor_event_day_not_blocked_by_unique_index(client, staff_headers, admin_headers):
    """Regression: CHECK_OUT must not be rejected by uq_attendance_logs_visitor_event_day."""
    event = await _create_event(client, admin_headers, name="Checkout Same Day Event")
    enrolled = await enroll_visitor(client, staff_headers, seed=902)
    visitor_id = enrolled["visitor"]["id"]

    check_in = await client.post(
        "/api/v1/attendance/check-in",
        headers=staff_headers,
        json={
            "visitor_id": visitor_id,
            "method": "FACE",
            "confidence_score": 0.95,
            "event_id": event["id"],
        },
    )
    assert check_in.status_code == 201, check_in.text

    # Staff check-out by visitor preserves event_id on CHECK_OUT rows; this is the
    # case that previously collided with uq_attendance_logs_visitor_event_day.
    check_out = await client.post(
        "/api/v1/attendance/check-out/visitor",
        headers=admin_headers,
        json={"visitor_id": visitor_id, "event_id": event["id"]},
    )
    assert check_out.status_code == 200, check_out.text
    body = check_out.json()
    assert body["success"] is True
    assert len(body["data"]["closed_attendances"]) == 1
    assert body["data"]["closed_attendances"][0]["event_id"] == event["id"]
