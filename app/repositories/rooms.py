from __future__ import annotations

import uuid
from datetime import date, datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.room import Room


def get(db: Session, room_id: uuid.UUID) -> Room | None:
    return db.get(Room, room_id)


def get_by_name(db: Session, name: str) -> Room | None:
    stmt = select(Room).where(func.lower(Room.name) == func.lower(name))
    result = db.execute(stmt).scalar_one_or_none()
    return result


def list_rooms(
    db: Session,
    *,
    page: int,
    page_size: int,
    search: str | None,
    is_active: bool | None,
) -> tuple[list[Room], int]:
    stmt = select(Room).order_by(Room.name.asc())

    if search:
        like = f"%{search}%"
        stmt = stmt.where(
            func.lower(Room.name).ilike(func.lower(like))
            | Room.description.ilike(func.lower(like))
        )

    if is_active is not None:
        stmt = stmt.where(Room.is_active == is_active)

    total = db.execute(func.count()).scalar_one() if False else 0
    # Count total
    count_stmt = select(func.count()).select_from(Room)
    if search:
        like = f"%{search}%"
        count_stmt = count_stmt.where(
            func.lower(Room.name).ilike(func.lower(like))
            | Room.description.ilike(func.lower(like))
        )
    if is_active is not None:
        count_stmt = count_stmt.where(Room.is_active == is_active)
    total = db.execute(count_stmt).scalar_one()

    stmt = stmt.offset((page - 1) * page_size).limit(page_size)
    rooms = db.execute(stmt).scalars().all()

    return rooms, total