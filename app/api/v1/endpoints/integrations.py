from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.api.dependencies import require_permissions
from app.core.database import get_db
from app.core.permissions import Permission
from app.models.user import User
from app.schemas.common import success_payload
from app.schemas.portal_sync import PortalMeetingBookingUpsert
from app.services import portal_sync_service

router = APIRouter(prefix="/integrations/portal", tags=["Portal Integrations"])


def _ip(request: Request) -> str | None:
    return request.client.host if request.client else None


@router.post("/meeting-bookings", status_code=201)
def upsert_meeting_booking(
    payload: PortalMeetingBookingUpsert,
    request: Request,
    user: User = Depends(require_permissions(Permission.EVENT_MANAGE)),
    db: Session = Depends(get_db),
):
    result = portal_sync_service.upsert_meeting_booking(
        db, data=payload, actor=user, ip_address=_ip(request)
    )
    return success_payload(
        data=result.model_dump(mode="json"),
        message="Meeting booking synced",
    )


@router.delete("/meeting-bookings/{external_event_id}")
def deactivate_meeting_booking(
    external_event_id: str,
    request: Request,
    user: User = Depends(require_permissions(Permission.EVENT_MANAGE)),
    db: Session = Depends(get_db),
):
    result = portal_sync_service.deactivate_meeting_booking(
        db,
        external_event_id=external_event_id,
        actor=user,
        ip_address=_ip(request),
    )
    return success_payload(
        data=result.model_dump(mode="json"),
        message="Meeting booking deactivated",
    )
