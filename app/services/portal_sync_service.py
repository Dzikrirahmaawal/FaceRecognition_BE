from __future__ import annotations

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.exceptions import ConflictError, NotFoundError, ValidationAppError
from app.core.types import utcnow
from app.models.event import Event
from app.models.room import Room
from app.models.user import User
from app.repositories import events as events_repo
from app.repositories import rooms as rooms_repo
from app.schemas.portal_sync import PortalMeetingBookingOut, PortalMeetingBookingUpsert
from app.services import audit_service


def _ensure_room(db: Session, *, room_name: str, external_room_id: str | None) -> Room:
    room: Room | None = None
    if external_room_id:
        room = db.query(Room).filter(Room.external_room_id == external_room_id).first()
    if room is None:
        room = rooms_repo.get_by_name(db, name=room_name.strip())
    if room is None:
        room = Room(
            name=room_name.strip(),
            external_room_id=external_room_id,
            is_active=True,
        )
        db.add(room)
        try:
            db.flush()
        except IntegrityError as exc:
            db.rollback()
            raise ConflictError("Room could not be created", error_code="ROOM_CONFLICT") from exc
        return room

    changed = False
    if room.name != room_name.strip():
        room.name = room_name.strip()
        changed = True
    if external_room_id and room.external_room_id != external_room_id:
        room.external_room_id = external_room_id
        changed = True
    if not room.is_active:
        room.is_active = True
        changed = True
    if changed:
        room.updated_at = utcnow()
        try:
            db.flush()
        except IntegrityError as exc:
            db.rollback()
            raise ConflictError("Room could not be updated", error_code="ROOM_CONFLICT") from exc
    return room


def upsert_meeting_booking(
    db: Session,
    *,
    data: PortalMeetingBookingUpsert,
    actor: User,
    ip_address: str | None,
) -> PortalMeetingBookingOut:
    if data.ends_at <= data.starts_at:
        raise ValidationAppError(
            "ends_at must be after starts_at",
            error_code="ENDS_AT_MUST_BE_AFTER_STARTS_AT",
        )

    external_room_id = data.external_room_id or data.room_name.strip().upper().replace(" ", "_")
    room = _ensure_room(db, room_name=data.room_name, external_room_id=external_room_id)

    event = db.query(Event).filter(Event.external_event_id == data.external_event_id).first()
    if event is None:
        event = Event(
            name=data.name.strip(),
            description=data.description,
            location=data.location or data.room_name,
            starts_at=data.starts_at,
            ends_at=data.ends_at,
            is_active=data.is_active,
            capacity=data.capacity,
            created_by=actor.id,
            room_id=room.id,
            external_event_id=data.external_event_id,
            deleted_at=None,
        )
        events_repo.add(db, event)
        action = "EVENT_CREATED"
        message = f'Event "{event.name}" created from portal'
    else:
        event.name = data.name.strip()
        event.description = data.description
        event.location = data.location or data.room_name
        event.starts_at = data.starts_at
        event.ends_at = data.ends_at
        event.is_active = data.is_active
        event.capacity = data.capacity
        event.room_id = room.id
        event.deleted_at = None
        event.updated_at = utcnow()
        action = "EVENT_UPDATED"
        message = f'Event "{event.name}" synced from portal'

    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise ConflictError("Meeting booking sync conflict", error_code="EVENT_CONFLICT") from exc

    audit_service.record(
        db,
        action=action,
        entity_type="event",
        entity_id=event.id,
        description=message,
        user_id=actor.id,
        ip_address=ip_address,
    )
    db.commit()
    db.refresh(event)
    return PortalMeetingBookingOut(
        event_id=str(event.id),
        room_id=str(room.id),
        external_event_id=data.external_event_id,
        name=event.name,
        is_active=event.is_active,
    )


def deactivate_meeting_booking(
    db: Session,
    *,
    external_event_id: str,
    actor: User,
    ip_address: str | None,
) -> PortalMeetingBookingOut:
    event = db.query(Event).filter(Event.external_event_id == external_event_id).first()
    if event is None:
        raise NotFoundError("Portal meeting not found", error_code="EVENT_NOT_FOUND")
    event.is_active = False
    event.deleted_at = utcnow()
    event.updated_at = utcnow()
    audit_service.record(
        db,
        action="EVENT_DEACTIVATED",
        entity_type="event",
        entity_id=event.id,
        description=f'Event "{event.name}" deactivated from portal',
        user_id=actor.id,
        ip_address=ip_address,
    )
    db.commit()
    db.refresh(event)
    return PortalMeetingBookingOut(
        event_id=str(event.id),
        room_id=str(event.room_id) if event.room_id else "",
        external_event_id=external_event_id,
        name=event.name,
        is_active=event.is_active,
    )
