from __future__ import annotations

import uuid

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.exceptions import ConflictError, NotFoundError, ValidationAppError
from app.models.event_participant import EventParticipant
from app.models.user import User
from app.repositories import event_participants as participants_repo
from app.schemas.event_participant import EventParticipantCreate
from app.schemas.visitor import VisitorCreate
from app.services import audit_service, event_service, visitor_service


def list_participants(db: Session, event_id: uuid.UUID) -> list[EventParticipant]:
    event_service.get_or_404(db, event_id)
    return participants_repo.list_for_event(db, event_id)


def add_participant(
    db: Session,
    *,
    event_id: uuid.UUID,
    data: EventParticipantCreate,
    actor: User,
    ip_address: str | None,
) -> EventParticipant:
    event = event_service.get_or_404(db, event_id)
    if event.deleted_at is not None:
        raise ConflictError("Event is deleted", error_code="EVENT_DELETED")

    visitor_id = data.visitor_id
    nik = (data.nik or data.external_participant_id or "").strip() or None
    if visitor_id is None:
        if not data.full_name:
            raise ValidationAppError(
                "visitor_id or full_name is required",
                error_code="PARTICIPANT_IDENTITY_REQUIRED",
            )
        if not nik:
            raise ValidationAppError(
                "nik is required",
                error_code="PARTICIPANT_NIK_REQUIRED",
            )
        visitor = visitor_service.create_visitor(
            db,
            data=VisitorCreate(
                full_name=data.full_name,
                company_name=data.company_name,
                job_title=data.job_title,
                department=data.department,
            ),
            actor=actor,
            ip_address=ip_address,
            commit=False,
        )
        visitor_id = visitor.id
    else:
        visitor_service.get_or_404(db, visitor_id)

    existing = participants_repo.get_for_event_visitor(db, event_id=event_id, visitor_id=visitor_id)
    if existing is not None:
        raise ConflictError(
            "Visitor is already a participant of this event",
            error_code="PARTICIPANT_EXISTS",
        )

    current = participants_repo.count_for_event(db, event_id)
    if current >= event.capacity:
        raise ConflictError(
            "Event participant capacity reached",
            error_code="EVENT_CAPACITY_REACHED",
            details={"capacity": event.capacity, "current": current},
        )

    participant = EventParticipant(
        event_id=event_id,
        visitor_id=visitor_id,
        role_label=data.role_label,
        external_participant_id=nik or data.external_participant_id,
    )
    participants_repo.add(db, participant)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise ConflictError(
            "Participant could not be added",
            error_code="PARTICIPANT_CONFLICT",
        ) from exc

    audit_service.record(
        db,
        action="EVENT_PARTICIPANT_ADDED",
        entity_type="event_participant",
        entity_id=participant.id,
        description=f"Participant added to event {event_id}",
        user_id=actor.id,
        ip_address=ip_address,
    )
    db.commit()
    db.refresh(participant)
    return participants_repo.get(db, participant.id) or participant


def remove_participant(
    db: Session,
    *,
    event_id: uuid.UUID,
    participant_id: uuid.UUID,
    actor: User,
    ip_address: str | None,
) -> None:
    event_service.get_or_404(db, event_id)
    participant = participants_repo.get(db, participant_id)
    if participant is None or participant.event_id != event_id:
        raise NotFoundError("Participant not found", error_code="PARTICIPANT_NOT_FOUND")
    participants_repo.delete(db, participant)
    audit_service.record(
        db,
        action="EVENT_PARTICIPANT_REMOVED",
        entity_type="event_participant",
        entity_id=participant_id,
        description=f"Participant removed from event {event_id}",
        user_id=actor.id,
        ip_address=ip_address,
    )
    db.commit()
