from __future__ import annotations

import uuid
from datetime import date, datetime
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.orm import Session

from app.api.dependencies import Actor, get_actor, require_permissions
from app.core.config import settings
from app.core.database import get_db
from app.core import ruang_rapat_database as rrd
from app.core.ruang_rapat_database import get_ruang_rapat_db
from app.core.exceptions import ConflictError, AuthenticationError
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


@router.get("/available", tags=["Ruang Rapat"])
def available_ruang_rapat(
    day: date | None = Query(None, alias="date"),
    actor: Actor = Depends(get_actor),
):
    # Require X-Kiosk-Token authentication
    if not actor.kiosk:
        raise AuthenticationError("X-Kiosk-Token required", error_code="KIOSK_TOKEN_REQUIRED")

    # Check portal feature is enabled
    if not settings.RUANG_RAPAT_PORTAL_ENABLED:
        raise ConflictError(
            "Portal feature is not enabled",
            error_code="PORTAL_NOT_ENABLED",
        )

    # Initialize portal engine if not already initialized
    rrd._init_portal_engine()

    # Check portal engine is available
    if rrd._portal_engine is None or rrd._portal_session_factory is None:
        raise ConflictError(
            "Portal database is not configured",
            error_code="RUANG_RAPAT_DB_NOT_CONFIGURED",
        )

    # Get a portal DB session
    portal_db = rrd._portal_session_factory()
    try:
        # Query active meetings from Portal dbo.RuangRapat
        from sqlalchemy import text

        rows = portal_db.execute(
            text(
                "SELECT RuangRapatPTPNVIIIId, NamaKegiatan, TanggalMulai, "
                "TanggalSelesai, JumlahPeserta, Verifikasi, IsActive "
                "FROM dbo.RuangRapat "
                "WHERE IsActive = 1"
            )
        ).fetchall()

        # Normalize Verifikasi and keep only approved (DISETUJUI) meetings
        approved = []
        for row in rows:
            verifikasi = str(row.Verifikasi).strip().upper() if row.Verifikasi else ""
            if verifikasi == "DISETUJUI":
                approved.append(row)

        # Resolve target day (Asia/Jakarta) and filter meetings whose
        # Jakarta date range includes that day.
        tz = ZoneInfo(settings.TIMEZONE)
        target_day = day if day is not None else datetime.now(tz).date()

        results = []
        for row in approved:
            ms = row.TanggalMulai
            me = row.TanggalSelesai
            if hasattr(ms, "astimezone"):
                ms_date = ms.astimezone(tz).date()
            else:
                ms_date = ms.date()
            if hasattr(me, "astimezone"):
                me_date = me.astimezone(tz).date()
            else:
                me_date = me.date()
            if not (ms_date <= target_day <= me_date):
                continue
            results.append(
                {
                    "RuangRapatPTPNVIIIId": str(row.RuangRapatPTPNVIIIId),
                    "NamaKegiatan": row.NamaKegiatan,
                    "TanggalMulai": row.TanggalMulai,
                    "TanggalSelesai": row.TanggalSelesai,
                    "JumlahPeserta": row.JumlahPeserta,
                    "Verifikasi": row.Verifikasi,
                    "IsActive": row.IsActive,
                }
            )

        return success_payload(
            data=results,
            message="Daftar ruang rapat yang tersedia",
        )
    finally:
        portal_db.close()
