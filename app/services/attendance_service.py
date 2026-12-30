from __future__ import annotations

import uuid
from datetime import datetime

from app.core.config import settings

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.exceptions import AppError, ConflictError, NotFoundError, ValidationAppError
from app.core.types import ensure_utc, utcnow
from app.models.attendance import AttendanceLog
from app.models.enums import AttendanceEventType, AttendanceMethod, VisitStatus
from app.models.visit import Visit
from app.repositories import attendance as attendance_repo
from app.repositories import consent as consent_repo
from app.repositories import events as events_repo
from app.repositories import kiosks as kiosks_repo
from app.repositories import visits as visits_repo
from app.repositories.base import paginate
from app.schemas.attendance import CheckInRequest
from app.services import audit_service, idempotency_service, report_service, visitor_service


def _visitor_summary(visitor) -> dict:  # noqa: ANN001
    return {
        "id": visitor.id,
        "visitor_code": visitor.visitor_code,
        "full_name": visitor.full_name,
        "company_name": visitor.company_name,
    }


def _response(
    *,
    message: str,
    visit: Visit,
    log: AttendanceLog,
) -> dict:
    return {
        "success": True,
        "message": message,
        "data": {
            "attendance_id": log.id,
            "visit_id": visit.id,
            "visitor": _visitor_summary(visit.visitor),
            "event_type": log.event_type.value,
            "event_timestamp": log.event_timestamp,
            "visit_status": visit.visit_status.value,
            "check_in_at": visit.check_in_at,
            "kiosk_id": log.kiosk_id,
            "event_id": log.event_id,
            "meeting_source": log.meeting_source,
            "external_meeting_id": log.external_meeting_id,
        },
        "meta": None,
    }


def _validate_kiosk(db: Session, actor, requested_kiosk_id: uuid.UUID | None) -> uuid.UUID | None:
    if actor.kiosk is not None:
        if requested_kiosk_id is not None and requested_kiosk_id != actor.kiosk.id:
            raise AppError(
                "Kiosk token does not match the requested kiosk_id",
                status_code=403,
                error_code="KIOSK_MISMATCH",
            )
        return actor.kiosk.id
    if requested_kiosk_id is None:
        return None
    kiosk = kiosks_repo.get(db, requested_kiosk_id)
    if kiosk is None:
        raise NotFoundError("Kiosk not found", error_code="KIOSK_NOT_FOUND")
    if not kiosk.is_active:
        raise ConflictError("Kiosk is inactive", error_code="KIOSK_INACTIVE")
    return kiosk.id


def _validate_event_for_checkin(db: Session, event_id: uuid.UUID):
    event = events_repo.get(db, event_id)
    if event is None:
        raise NotFoundError("Event not found", error_code="EVENT_NOT_FOUND")
    if event.deleted_at is not None or not event.is_active:
        raise ConflictError("Event is not available for check-in", error_code="EVENT_NOT_AVAILABLE")
    today = report_service.local_today()
    start, end = report_service.day_bounds(today)
    starts_at = ensure_utc(event.starts_at)
    ends_at = ensure_utc(event.ends_at)
    if starts_at is None or ends_at is None or not (starts_at < end and ends_at > start):
        raise ConflictError("Event is not scheduled for today", error_code="EVENT_NOT_AVAILABLE")
    return event


def _validate_kiosk_room_for_event(db: Session, kiosk_id: uuid.UUID, event: Event) -> None:
    kiosk = kiosks_repo.get(db, kiosk_id)
    if kiosk is None:
        raise NotFoundError("Kiosk not found", error_code="KIOSK_NOT_FOUND")
    if kiosk.room_id is None:
        raise ConflictError(
            "Kiosk is not assigned to a room. "
            "Contact administration to assign a room to this kiosk.",
            error_code="KIOSK_NOT_ASSIGNED_TO_ROOM",
        )
    if event.room_id is not None and event.room_id != kiosk.room_id:
        raise ConflictError(
            "Event is not in the kiosk's assigned room. "
            "The kiosk is assigned to room {kiosk_room} but this event is in room {event_room}."
            .format(
                kiosk_room=kiosk.room_id,
                event_room=event.room_id,
            ),
            error_code="EVENT_NOT_IN_KIOSK_ROOM",
        )


def _ensure_biometric_authorization(db: Session, visitor_id: uuid.UUID, method: AttendanceMethod) -> None:
    if method == AttendanceMethod.FACE and not consent_repo.is_biometric_authorized(db, visitor_id):
        raise AppError(
            "Biometric processing is not authorized for this visitor",
            status_code=403,
            error_code="BIOMETRIC_AUTHORIZATION_REQUIRED",
        )


def _idempotency_payload(data, effective_kiosk_id: uuid.UUID | None) -> dict:
    return {
        "visitor_id": data.visitor_id,
        "visit_id": data.visit_id,
        "purpose": getattr(data, "purpose", None),

        "method": data.method,
        "confidence_score": data.confidence_score,
        "kiosk_id": effective_kiosk_id,
    }


def check_in(
    db: Session,
    *,
    data: CheckInRequest,
    actor,
    ip_address: str | None,
    idempotency_key: str | None,
) -> tuple[int, dict]:
    effective_kiosk_id = _validate_kiosk(db, actor, data.kiosk_id)
    payload = _idempotency_payload(data, effective_kiosk_id)
    scope = "attendance:check-in"
    if idempotency_key:
        cached = idempotency_service.get_cached(db, idempotency_key, scope, payload)
        if cached is not None:
            return cached

    visitor = visitor_service.get_or_404(db, data.visitor_id, for_update=True)
    if not visitor.is_active:
        raise ConflictError("Visitor is inactive", error_code="VISITOR_INACTIVE")
    _ensure_biometric_authorization(db, visitor.id, data.method)


    # Portal meeting check-in (GAP 1)
    if (data.meeting_source or "").upper() == "PORTAL" and data.external_meeting_id:
        if not settings.RUANG_RAPAT_PORTAL_ENABLED:
            raise ConflictError(
                "Portal feature is not enabled",
                error_code="PORTAL_NOT_ENABLED",
            )
        # Validate Portal meeting against dbo.RuangRapat via dedicated session
        from app.core.ruang_rapat_database import get_ruang_rapat_db
        from app.services.ruang_rapat_service import _validate_portal_meeting_for_checkin

        ruang_db_gen = get_ruang_rapat_db()
        ruang_db = next(ruang_db_gen)
        try:
            _validate_portal_meeting_for_checkin(ruang_db, data.external_meeting_id)
        finally:
            ruang_db.close()
    elif data.event_id is not None:
        event = _validate_event_for_checkin(db, data.event_id)
        _validate_kiosk_room_for_event(db, effective_kiosk_id, event)
    else:
        events_today = events_repo.get_available_today(db, report_service.local_today())
        if events_today:
            raise ValidationAppError(
                "An event is required for check-in today",
                error_code="EVENT_REQUIRED",
                details={
                    "available_events": [
                        {"id": str(available.id), "name": available.name}
                        for available in events_today
                    ]
                },
            )

    visit: Visit | None = None
    if data.event_id is not None:
        visit = visits_repo.get_active_for_visitor(db, visitor.id, for_update=True)
        if visit is None:
            visit = Visit(
                visitor_id=visitor.id,
                purpose=data.purpose,
                visit_status=VisitStatus.CHECKED_IN,
                check_in_at=utcnow(),
                active_visit_key=visitor.id,
            )
            visits_repo.add(db, visit)
            try:
                db.flush()
            except IntegrityError as exc:
                db.rollback()
                visit = visits_repo.get_active_for_visitor(db, visitor.id, for_update=True)
                if visit is None or visit.visit_status != VisitStatus.CHECKED_IN:
                    raise ConflictError(
                        "Visitor already has an active visit",
                        error_code="ACTIVE_VISIT_EXISTS",
                    ) from exc
        elif visit.visit_status == VisitStatus.WAITING:
            visit.visit_status = VisitStatus.CHECKED_IN
            visit.check_in_at = utcnow()
            visit.active_visit_key = visitor.id
            if data.purpose and not visit.purpose:
                visit.purpose = data.purpose
        elif visit.visit_status == VisitStatus.CHECKED_IN:
            # Already checked in – check if this is the same event today.
            # If same event → ALREADY_CHECKED_IN_EVENT; if different event → allow
            # (update the existing visit).  The DB-level filtered unique index
            # on AttendanceLog prevents true duplicate CHECK_IN for the same
            # event on the same day.
            start, end = report_service.day_bounds(report_service.local_today())
            duplicate = attendance_repo.get_event_check_in_for_visitor_day(
                db, visitor.id, data.event_id, start, end
            )
            if duplicate is not None:
                raise ConflictError(
                    "Visitor is already checked in to this event today",
                    error_code="ALREADY_CHECKED_IN_EVENT",
                    details={"event_id": str(data.event_id), "event_name": event.name},
                )
            # Different event – allow check-in by updating the existing visit
            visit.check_in_at = utcnow()
            if data.purpose and not visit.purpose:
                visit.purpose = data.purpose
    elif data.visit_id is not None:
        visit = visits_repo.get(db, data.visit_id, for_update=True)
        if visit is None:
            raise NotFoundError("Visit not found", error_code="VISIT_NOT_FOUND")
        if visit.visitor_id != visitor.id:
            raise ConflictError("Visit does not belong to this visitor", error_code="VISIT_VISITOR_MISMATCH")
        if visit.visit_status in {VisitStatus.CHECKED_OUT, VisitStatus.CANCELLED}:
            raise ConflictError("Visit is already closed", error_code="VISIT_NOT_ACTIVE")
        if visit.visit_status == VisitStatus.CHECKED_IN:
            # Check if there's already a CHECK_IN attendance log for this visit.
            # If yes → duplicate check-in to the same visit (block it).
            # If no → allow (e.g. re-check-in or different meeting via same visit).
            existing = attendance_repo.get_original_for_visit(db, visit.id, AttendanceEventType.CHECK_IN)
            if existing is not None:
                raise ConflictError(
                    "Visitor is already checked in",
                    error_code="ALREADY_CHECKED_IN",
                    details={"visit_id": str(visit.id)},
                )
            # Different check-in allowed: update the visit check-in time
            visit.check_in_at = utcnow()
            if data.purpose and not visit.purpose:
                visit.purpose = data.purpose
    elif (data.meeting_source or "").upper() == "PORTAL" and data.external_meeting_id:
        # Portal meeting visit: reuse visit, update check_in_at
        # Different Portal meetings on the same day are allowed;
        # the database-level filtered unique index prevents same-meeting duplicates
        visit = visits_repo.get_active_for_visitor(db, visitor.id, for_update=True)
        if visit is None:
            visit = Visit(
                visitor_id=visitor.id,
                purpose=data.purpose,
                visit_status=VisitStatus.CHECKED_IN,
                check_in_at=utcnow(),
                active_visit_key=visitor.id,
            )
            visits_repo.add(db, visit)
        elif visit.visit_status == VisitStatus.WAITING:
            visit.visit_status = VisitStatus.CHECKED_IN
            visit.check_in_at = utcnow()
            visit.active_visit_key = visitor.id
            if data.purpose and not visit.purpose:
                visit.purpose = data.purpose
        # If visit is already CHECKED_IN, allow (different meeting same day);
        # the DB filtered unique index prevents same-meeting duplicates
    else:
        visit = visits_repo.get_active_for_visitor(db, visitor.id, for_update=True)
        if visit is not None and visit.visit_status == VisitStatus.CHECKED_IN:
            # Allow check-in: the DB unique constraints
            # (uq_visits_one_checked_in_per_visitor, uq_visits_active_key)
            # prevent true duplicates. We permit the operation here and
            # rely on constraint enforcement later; if an IntegrityError
            # occurs it will be caught by the caller.
            pass

    now = utcnow()
    if visit is None:
        visit = Visit(
            visitor_id=visitor.id,
            purpose=data.purpose,

            visit_status=VisitStatus.CHECKED_IN,
            check_in_at=now,
            active_visit_key=visitor.id,
        )
        visits_repo.add(db, visit)
        try:
            db.flush()
        except IntegrityError as exc:
            db.rollback()
            raise ConflictError(
                "Visitor is already checked in",
                error_code="ALREADY_CHECKED_IN",
                details={"visit_id": str(visit.id) if 'visit' in dir() else None},
            ) from exc
    else:
        visit.visit_status = VisitStatus.CHECKED_IN
        visit.check_in_at = now
        visit.active_visit_key = visitor.id
        if data.purpose and not visit.purpose:
            visit.purpose = data.purpose



    if data.event_id is not None:
        start, end = report_service.day_bounds(report_service.local_today())
        duplicate = attendance_repo.get_event_check_in_for_visitor_day(
            db, visitor.id, data.event_id, start, end
        )
        if duplicate is not None:
            raise ConflictError(
                "Visitor is already checked in to this event today",
                error_code="ALREADY_CHECKED_IN_EVENT",
                details={"event_id": str(data.event_id), "event_name": event.name},
            )
    elif (data.meeting_source or "").upper() == "PORTAL" and data.external_meeting_id:
        # Meeting-specific duplicate check for Portal meetings:
        # a visitor cannot check in twice to the same Portal meeting
        existing = attendance_repo.get_check_in_for_portal_meeting(
            db, visitor.id, data.external_meeting_id
        )
        if existing is not None:
            raise ConflictError(
                "Visitor is already checked in to this meeting",
                error_code="ALREADY_CHECKED_IN",
            )
    else:
        existing = attendance_repo.get_original_for_visit(db, visit.id, AttendanceEventType.CHECK_IN)
        if existing is not None:
            raise ConflictError(
                "Visitor is already checked in",
                error_code="ALREADY_CHECKED_IN",
                details={"visit_id": str(visit.id)},
            )

    event_unique_key_value = (
        f"{visit.id}:{data.event_id}:CHECK_IN" if data.event_id is not None
        else f"{visit.id}:{data.external_meeting_id}:CHECK_IN"
        if data.meeting_source == "PORTAL" and data.external_meeting_id
        else f"{visit.id}:{data.meeting_source or 'manual'}:CHECK_IN"
        if data.meeting_source
        else f"{visit.id}:CHECK_IN"
    )
    log = AttendanceLog(
        visit_id=visit.id,
        visitor_id=visitor.id,
        event_type=AttendanceEventType.CHECK_IN,
        event_timestamp=now,
        kiosk_id=effective_kiosk_id,
        confidence_score=data.confidence_score,
        event_unique_key=event_unique_key_value,
        meeting_source=data.meeting_source,
        external_meeting_id=data.external_meeting_id,
        recorded_by_user_id=getattr(actor, "user_id", getattr(actor, "id", None)),
        event_id=data.event_id,
    )
    attendance_repo.add(db, log)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        if idempotency_key:
            cached = idempotency_service.get_cached(db, idempotency_key, scope, payload)
            if cached is not None:
                return cached
        raise ConflictError(
            "Check-in conflicted with a concurrent request",
            error_code="DUPLICATE_ATTENDANCE",
        ) from exc
    audit_service.record(
        db,
        action="ATTENDANCE_CHECK_IN",
        entity_type="visit",
        entity_id=visit.id,
        description=f"Visitor {visitor.visitor_code} checked in via {data.method.value}",
        user_id=getattr(actor, "user_id", getattr(actor, "id", None)),
        ip_address=ip_address,
    )
    response = _response(message="Visitor checked in successfully", visit=visit, log=log)
    if idempotency_key:
        idempotency_service.save(
            db,
            key=idempotency_key,
            scope=scope,
            payload=payload,
            status_code=201,
            body=response,
            user_id=getattr(actor, "user_id", getattr(actor, "id", None)),
        )
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        if idempotency_key:
            cached = idempotency_service.get_cached(db, idempotency_key, scope, payload)
            if cached is not None:
                return cached
        raise ConflictError(
            "Check-in conflicted with a concurrent request",
            error_code="DUPLICATE_ATTENDANCE",
        ) from exc
    db.refresh(log)
    db.refresh(visit)
    response["data"]["attendance_id"] = log.id
    return 201, response


def list_attendance(
    db: Session,
    *,
    page: int,
    page_size: int,
    visitor_id: uuid.UUID | None,
    event_type: AttendanceEventType | None,
    event_id: uuid.UUID | None,
    date_from: datetime | None,
    date_to: datetime | None,
    kiosk_id: uuid.UUID | None,
):
    stmt = attendance_repo.list_attendance(
        db,
        page,
        page_size,
        visitor_id=visitor_id,
        event_type=event_type,
        event_id=event_id,
        date_from=date_from,
        date_to=date_to,
        kiosk_id=kiosk_id,
    )
    return paginate(db, stmt, page, page_size)


def get_attendance_or_404(db: Session, attendance_id: uuid.UUID) -> AttendanceLog:
    log = attendance_repo.get(db, attendance_id)
    if log is None:
        raise NotFoundError("Attendance record not found", error_code="ATTENDANCE_NOT_FOUND")
    return log


def correct_attendance(
    db: Session,
    *,
    attendance_id: uuid.UUID,
    corrected_event_type: AttendanceEventType,
    corrected_timestamp: datetime,
    reason: str,
    actor,
    ip_address: str | None,
) -> AttendanceLog:
    original = get_attendance_or_404(db, attendance_id)
    if original.is_correction:
        raise ConflictError("Corrections cannot be corrected", error_code="INVALID_CORRECTION_TARGET")
    if corrected_event_type != original.event_type:
        raise AppError(
            "Changing an event type is not supported. Cancel the visit and create a new one instead.",
            status_code=422,
            error_code="UNSUPPORTED_CORRECTION",
        )
    correction = AttendanceLog(
        visit_id=original.visit_id,
        visitor_id=original.visitor_id,
        event_type=corrected_event_type,
        event_timestamp=corrected_timestamp,
        kiosk_id=original.kiosk_id,
        confidence_score=original.confidence_score,
        is_correction=True,
        correction_of_id=original.id,
        correction_reason=reason[:255],
        recorded_by_user_id=getattr(actor, "user_id", getattr(actor, "id", None)),
    )
    attendance_repo.add(db, correction)
    visit = visits_repo.get(db, original.visit_id, for_update=True)
    if visit is not None:
        if corrected_event_type == AttendanceEventType.CHECK_IN:
            visit.check_in_at = corrected_timestamp
        else:
            raise AppError(
                "Changing event type to CHECK_OUT is not supported. "
                "Cancel the visit and create a new one instead.",
                status_code=422,
                error_code="UNSUPPORTED_CORRECTION",
            )
    audit_service.record(
        db,
        action="ATTENDANCE_CORRECTED",
        entity_type="attendance_log",
        entity_id=original.id,
        description=f"Correction appended. Reason: {reason}"[:1000],
        user_id=getattr(actor, "user_id", getattr(actor, "id", None)),
        ip_address=ip_address,
    )
    db.commit()
    db.refresh(correction)
    return correction
