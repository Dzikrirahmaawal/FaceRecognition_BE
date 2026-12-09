from __future__ import annotations

import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.models.event_participant import EventParticipant


def get(db: Session, participant_id: uuid.UUID) -> EventParticipant | None:
    return db.scalars(
        select(EventParticipant)
        .where(EventParticipant.id == participant_id)
        .options(joinedload(EventParticipant.visitor))
    ).first()


def get_for_event_visitor(
    db: Session, *, event_id: uuid.UUID, visitor_id: uuid.UUID
) -> EventParticipant | None:
    return db.scalars(
        select(EventParticipant).where(
            EventParticipant.event_id == event_id,
            EventParticipant.visitor_id == visitor_id,
        )
    ).first()


def list_for_event(db: Session, event_id: uuid.UUID) -> list[EventParticipant]:
    stmt = (
        select(EventParticipant)
        .where(EventParticipant.event_id == event_id)
        .options(joinedload(EventParticipant.visitor))
        .order_by(EventParticipant.created_at.asc())
    )
    return list(db.scalars(stmt).unique().all())


def count_for_event(db: Session, event_id: uuid.UUID) -> int:
    return int(
        db.scalar(
            select(func.count()).select_from(EventParticipant).where(EventParticipant.event_id == event_id)
        )
        or 0
    )


def add(db: Session, participant: EventParticipant) -> EventParticipant:
    db.add(participant)
    return participant


def delete(db: Session, participant: EventParticipant) -> None:
    db.delete(participant)
