from __future__ import annotations

import uuid
from datetime import date, datetime

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.orm import Session

from app.api.dependencies import Actor, require_actor, require_permissions
from app.core.database import get_db
from app.core.permissions import Permission
from app.models.room import Room
from app.repositories.base import paginate
from app.schemas.common import pagination_meta, success_payload
from app.schemas.room import RoomCreate, RoomOut, RoomUpdate, RoomListItem
from app.services import room_service

router = APIRouter(prefix="/rooms", tags=["Rooms"])


def _ip(request: Request) -> str | None:
    return request.client.host if request.client else None


@router.post("", status_code=201)
def create_room(
    payload: RoomCreate,
    request: Request,
    user: ... = Depends(require_permissions(Permission.KIOSK_MANAGE)),
    db: Session = Depends(get_db),
):
    room = room_service.create_room(
        db, data=payload, actor=user, ip_address=_ip(request)
    )
    return success_payload(
        data=RoomOut.model_validate(room).model_dump(mode="json"),
        message="Room created",
    )


@router.get("")
def list_rooms(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
    search: str | None = Query(None, max_length=200),
    is_active: bool | None = Query(None),
    _: User = Depends(require_permissions(Permission.KIOSK_READ)),
    db: Session = Depends(get_db),
):
    items, total = room_service.list_rooms(
        db,
        page=page,
        page_size=page_size,
        search=search,
        is_active=is_active,
    )
    return success_payload(
        data=[RoomListItem.model_validate(item).model_dump(mode="json") for item in items],
        message="Rooms retrieved",
        meta=pagination_meta(page, page_size, total),
    )


@router.get("/{room_id}")
def get_room(
    room_id: uuid.UUID,
    _: User = Depends(require_permissions(Permission.KIOSK_READ)),
    db: Session = Depends(get_db),
):
    room = room_service.get_or_404(db, room_id)
    return success_payload(
        data=RoomOut.model_validate(room).model_dump(mode="json"),
        message="Room retrieved",
    )


@router.patch("/{room_id}")
def update_room(
    room_id: uuid.UUID,
    payload: RoomUpdate,
    request: Request,
    user: ... = Depends(require_permissions(Permission.KIOSK_MANAGE)),
    db: Session = Depends(get_db),
):
    room = room_service.update_room(
        db, room_id=room_id, data=payload, actor=user, ip_address=_ip(request)
    )
    return success_payload(
        data=RoomOut.model_validate(room).model_dump(mode="json"),
        message="Room updated",
    )


@router.delete("/{room_id}")
def delete_room(
    room_id: uuid.UUID,
    request: Request,
    user: ... = Depends(require_permissions(Permission.KIOSK_MANAGE)),
    db: Session = Depends(get_db),
):
    room = room_service.soft_delete_room(
        db, room_id=room_id, actor=user, ip_address=_ip(request)
    )
    return success_payload(
        data=RoomOut.model_validate(room).model_dump(mode="json"),
        message="Room soft-deleted. Events and kiosks linked to the room are retained.",
    )


@router.get("/available")
def available_rooms(
    is_active: bool = Query(True),
    _: User = Depends(require_actor(Permission.KIOSK_READ, allow_kiosk=True)),
    db: Session = Depends(get_db),
):
    rooms = room_service.get_available_rooms(db, is_active=is_active)
    return success_payload(
        data=[RoomListItem.model_validate(item).model_dump(mode="json") for item in rooms],
        message="Available rooms retrieved",
    )