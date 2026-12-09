from __future__ import annotations

import uuid
from datetime import date

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.orm import Session

from app.api.dependencies import Actor, require_actor, require_permissions
from app.core.database import get_db
from app.core.permissions import Permission
from app.models.event import Event
from app.models.user import User
from app.repositories import event_participants as participants_repo
from app.schemas.common import pagination_meta, success_payload
from app.schemas.event import EventAvailableOut, EventCreate, EventOut, EventUpdate
from app.schemas.event_participant import EventParticipantCreate, EventParticipantOut
from app.schemas.visitor import VisitorSummary
from app.services import event_participant_service, event_service, report_service

router = APIRouter(prefix="/events", tags=["Events"])


def _ip(request: Request) -> str | None:
    return request.client.host if request.client else None


def _event_out(db: Session, event: Event) -> dict:
    payload = EventOut.model_validate(event).model_dump(mode="json")
    payload["participant_count"] = participants_repo.count_for_event(db, event.id)
    return payload


def _participant_out(participant) -> dict:
    data = EventParticipantOut.model_validate(participant).model_dump(mode="json")
    if participant.visitor is not None:
        data["visitor"] = VisitorSummary.model_validate(participant.visitor).model_dump(mode="json")
    return data


@router.post("", status_code=201)
def create_event(
    payload: EventCreate,
    request: Request,
    user: User = Depends(require_permissions(Permission.EVENT_MANAGE)),
    db: Session = Depends(get_db),
):
    event = event_service.create_event(
        db, data=payload, actor=user, ip_address=_ip(request)
    )
    return success_payload(data=_event_out(db, event), message="Event created")


@router.get("")
def list_events(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
    search: str | None = Query(None, max_length=200),
    is_active: bool | None = Query(None),
    include_deleted: bool = Query(False),
    date_from: date | None = Query(None),
    date_to: date | None = Query(None),
    _: User = Depends(require_permissions(Permission.EVENT_READ)),
    db: Session = Depends(get_db),
):
    items, total = event_service.list_events(
        db,
        page=page,
        page_size=page_size,
        search=search,
        is_active=is_active,
        include_deleted=include_deleted,
        date_from=date_from,
        date_to=date_to,
    )
    return success_payload(
        data=[_event_out(db, item) for item in items],
        message="Events retrieved",
        meta=pagination_meta(page, page_size, total),
    )


@router.get("/available")
def available_events(
    day: date | None = Query(None, alias="date"),
    actor: Actor = Depends(require_actor(Permission.EVENT_READ, allow_kiosk=True)),
    db: Session = Depends(get_db),
):
    target_day = day or report_service.local_today()
    events = event_service.get_available_events(db, target_day)
    return success_payload(
        data=[EventAvailableOut.model_validate(item).model_dump(mode="json") for item in events],
        message="Available events retrieved",
    )


@router.get("/{event_id}")
def get_event(
    event_id: uuid.UUID,
    _: User = Depends(require_permissions(Permission.EVENT_READ)),
    db: Session = Depends(get_db),
):
    event = event_service.get_or_404(db, event_id)
    return success_payload(data=_event_out(db, event), message="Event retrieved")


@router.patch("/{event_id}")
def update_event(
    event_id: uuid.UUID,
    payload: EventUpdate,
    request: Request,
    user: User = Depends(require_permissions(Permission.EVENT_MANAGE)),
    db: Session = Depends(get_db),
):
    event = event_service.update_event(
        db, event_id=event_id, data=payload, actor=user, ip_address=_ip(request)
    )
    return success_payload(data=_event_out(db, event), message="Event updated")


@router.put("/{event_id}")
def replace_event(
    event_id: uuid.UUID,
    payload: EventUpdate,
    request: Request,
    user: User = Depends(require_permissions(Permission.EVENT_MANAGE)),
    db: Session = Depends(get_db),
):
    if payload.name is None:
        from app.core.exceptions import ValidationAppError

        raise ValidationAppError(
            "name is required for full update", error_code="NAME_REQUIRED"
        )
    event = event_service.update_event(
        db, event_id=event_id, data=payload, actor=user, ip_address=_ip(request)
    )
    return success_payload(data=_event_out(db, event), message="Event updated")


@router.delete("/{event_id}")
def delete_event(
    event_id: uuid.UUID,
    request: Request,
    user: User = Depends(require_permissions(Permission.EVENT_MANAGE)),
    db: Session = Depends(get_db),
):
    event = event_service.soft_delete_event(
        db, event_id=event_id, actor=user, ip_address=_ip(request)
    )
    return success_payload(
        data=_event_out(db, event),
        message="Event soft-deleted. Attendance history linked to the event is retained.",
    )


@router.get("/{event_id}/participants")
def list_participants(
    event_id: uuid.UUID,
    _: User = Depends(require_permissions(Permission.EVENT_READ)),
    db: Session = Depends(get_db),
):
    items = event_participant_service.list_participants(db, event_id)
    return success_payload(
        data=[_participant_out(item) for item in items],
        message="Event participants retrieved",
    )


@router.post("/{event_id}/participants", status_code=201)
def add_participant(
    event_id: uuid.UUID,
    payload: EventParticipantCreate,
    request: Request,
    user: User = Depends(require_permissions(Permission.EVENT_MANAGE)),
    db: Session = Depends(get_db),
):
    participant = event_participant_service.add_participant(
        db,
        event_id=event_id,
        data=payload,
        actor=user,
        ip_address=_ip(request),
    )
    return success_payload(
        data=_participant_out(participant),
        message="Participant added",
    )


@router.delete("/{event_id}/participants/{participant_id}")
def remove_participant(
    event_id: uuid.UUID,
    participant_id: uuid.UUID,
    request: Request,
    user: User = Depends(require_permissions(Permission.EVENT_MANAGE)),
    db: Session = Depends(get_db),
):
    event_participant_service.remove_participant(
        db,
        event_id=event_id,
        participant_id=participant_id,
        actor=user,
        ip_address=_ip(request),
    )
    return success_payload(data=None, message="Participant removed")
