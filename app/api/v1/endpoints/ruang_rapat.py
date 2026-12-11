from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.orm import Session

from app.api.dependencies import require_permissions
from app.core.database import get_db
from app.core.ruang_rapat_database import get_ruang_rapat_db
from app.core.permissions import Permission
from app.models.user import User
from app.schemas.common import success_payload
from app.schemas.ruang_rapat import RuangRapatUpsert
from app.services import ruang_rapat_service

router = APIRouter(tags=["Ruang Rapat"])


def _ip(request: Request) -> str | None:
    return request.client.host if request.client else None


@router.post("/integrations/portal/ruang-rapat")
def upsert_portal_ruang_rapat(
    payload: RuangRapatUpsert,
    request: Request,
    user: User = Depends(require_permissions(Permission.EVENT_MANAGE)),
    db: Session = Depends(get_db),
    ruang_db: Session = Depends(get_ruang_rapat_db),
):
    result = ruang_rapat_service.upsert_approved_booking(
        ruang_db, data=payload, actor=user, ip_address=_ip(request), audit_db=db
    )
    return success_payload(
        data=result.model_dump(mode="json"),
        message="Data ruang rapat disalin",
    )


@router.delete("/integrations/portal/ruang-rapat/{booking_id}")
def deactivate_portal_ruang_rapat(
    booking_id: uuid.UUID,
    request: Request,
    user: User = Depends(require_permissions(Permission.EVENT_MANAGE)),
    db: Session = Depends(get_db),
    ruang_db: Session = Depends(get_ruang_rapat_db),
):
    result = ruang_rapat_service.deactivate_booking(
        ruang_db, booking_id=booking_id, actor=user, ip_address=_ip(request), audit_db=db
    )
    return success_payload(
        data=result.model_dump(mode="json"),
        message="Data ruang rapat dihapus",
    )


@router.get("/ruang-rapat")
def list_ruang_rapat(
    bulan: int | None = Query(None, ge=1, le=12),
    tahun: int | None = Query(None, ge=2000, le=2100),
    search: str | None = Query(None, max_length=200),
    _: User = Depends(require_permissions(Permission.EVENT_READ)),
    db: Session = Depends(get_ruang_rapat_db),
):
    items = ruang_rapat_service.list_bookings(db, bulan=bulan, tahun=tahun, search=search)
    return success_payload(
        data=[item.model_dump(mode="json") for item in items],
        message="Daftar acara dan ruang rapat",
        meta={"total": len(items)},
    )


@router.get("/ruang-rapat/{booking_id}")
def get_ruang_rapat(
    booking_id: uuid.UUID,
    _: User = Depends(require_permissions(Permission.EVENT_READ)),
    db: Session = Depends(get_ruang_rapat_db),
):
    item = ruang_rapat_service.get_booking(db, booking_id)
    return success_payload(
        data=item.model_dump(mode="json"),
        message="Detail ruang rapat",
    )
