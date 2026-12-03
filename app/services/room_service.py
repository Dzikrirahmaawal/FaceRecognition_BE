from __future__ import annotations

import uuid
from datetime import date, datetime

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.exceptions import ConflictError, NotFoundError, ValidationAppError
from app.core.types import utcnow
from app.models.room import Room
from app.repositories import rooms as rooms_repo
from app.schemas.room import RoomCreate, RoomUpdate, RoomOut, RoomListItem
from app.services import audit_service


def get_or_404(db: Session, room_id: uuid.UUID) -> Room:
    room = rooms_repo.get(db, room_id)
    if room is None:
        raise NotFoundError("Room not found", error_code="ROOM_NOT_FOUND")
    return room


def create_room(
    db: Session,
    *,
    data: RoomCreate,
    actor: ...,
    ip_address: str | None,
) -> Room:
    existing = rooms_repo.get_by_name(db, name=data.name.strip())
    if existing is not None:
        raise ConflictError(
            "A room with this name already exists.", error_code="ROOM_NAME_EXISTS"
        )

    room = Room(
        name=data.name.strip(),
        description=(data.description or "").strip() if data.description else None,
    )
    db.add(room)
    db.commit()
    db.refresh(room)
    audit_service.log_action(
        db,
        actor=actor,
        action="room_create",
        entity_type="room",
        entity_id=str(room.id),
        description=f"Room created: {room.name}",
        ip_address=ip_address,
    )
    return room


def list_rooms(
    db: Session,
    *,
    page: int,
    page_size: int,
    search: str | None,
    is_active: bool | None,
) -> tuple[list[Room], int]:
    query = db.query(Room)

    if search:
        query = func.lower(Room.name).contains(func.lower(search))

    if is_active is not None:
        query = query.filter(Room.is_active == is_active)

    total = query.count()
    rooms = query.order_by(Room.name.asc()).offset((page - 1) * page_size).limit(page_size).all()

    return rooms, total


def update_room(
    db: Session,
    *,
    room_id: uuid.UUID,
    data: RoomUpdate,
    actor: ...,
    ip_address: str | None,
) -> Room:
    room = rooms_repo.get(db, room_id)
    if room is None:
        raise NotFoundError("Room not found", error_code="ROOM_NOT_FOUND")

    updates = data.model_dump(exclude_unset=True)
    if "name" in updates:
        new_name = updates["name"].strip()
        existing = rooms_repo.get_by_name(db, name=new_name)
        if existing is not None and existing.id != room.id:
            raise ConflictError(
                "A room with this name already exists.", error_code="ROOM_NAME_EXISTS"
            )
        room.name = new_name

    if "description" in updates:
        room.description = updates["description"].strip() if updates["description"] else None

    if "is_active" in updates:
        room.is_active = updates["is_active"]

    room.updated_at = utcnow()
    db.commit()
    db.refresh(room)
    audit_service.log_action(
        db,
        actor=actor,
        action="room_update",
        entity_type="room",
        entity_id=str(room.id),
        description=f"Room updated: {room.name}",
        ip_address=ip_address,
    )
    return room


def soft_delete_room(
    db: Session,
    *,
    room_id: uuid.UUID,
    actor: ...,
    ip_address: str | None,
) -> Room:
    room = rooms_repo.get(db, room_id)
    if room is None:
        raise NotFoundError("Room not found", error_code="ROOM_NOT_FOUND")

    # Check if room is used by any active events or kiosks
    from app.models.event import Event
    from app.models.kiosk import Kiosk

    active_events = db.query(Event).filter(
        Event.room_id == room.id, Event.is_active == True
    ).count()
    kiosks_in_room = db.query(Kiosk).filter(
        Kiosk.room_id == room.id, Kiosk.is_active == True
    ).count()

    if active_events > 0 or kiosks_in_room > 0:
        raise ValidationAppError(
            f"Cannot deactivate room: {active_events} active event(s) and "
            f"{kiosks_in_room} active kiosk(s) are using this room.",
            error_code="ROOM_HAS_ACTIVE_USERS",
        )

    room.is_active = False
    room.deleted_at = utcnow()
    db.commit()
    db.refresh(room)
    audit_service.log_action(
        db,
        actor=actor,
        action="room_delete",
        entity_type="room",
        entity_id=str(room.id),
        description=f"Room soft-deleted: {room.name}",
        ip_address=ip_address,
    )
    return room


def get_available_rooms(
    db: Session,
    *,
    is_active: bool,
) -> list[Room]:
    query = db.query(Room)
    if is_active:
        query = query.filter(Room.is_active == True)
    return query.order_by(Room.name.asc()).all()