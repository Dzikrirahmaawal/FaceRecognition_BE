from __future__ import annotations

import logging
import uuid
from datetime import datetime
from zoneinfo import ZoneInfo

from sqlalchemy import extract, func, or_, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.exceptions import ConflictError, NotFoundError, AppError, ValidationAppError
from app.core.types import utcnow
from app.models.ruang_rapat import RuangRapat
from app.models.user import User
from app.schemas.ruang_rapat import RuangRapatOut, RuangRapatSyncOut, RuangRapatUpsert
from app.services import audit_service

APPROVED_STATUS = "DISETUJUI"
logger = logging.getLogger("app")


def _assert_not_production(db: Session, operation: str) -> None:
    """Raise AppError if the current data source is production (read-only)."""
    if settings.RUANG_RAPAT_DATA_SOURCE == "production":
        raise AppError(
            f"{operation} tidak diizinkan pada koneksi production read-only",
            status_code=503,
            error_code="RUANG_RAPAT_PROD_READ_ONLY",
        )


def _record_audit(
    db: Session,
    audit_db: Session | None,
    *,
    action: str,
    entity_id: str,
    description: str,
    actor: User,
    ip_address: str | None,
) -> None:
    target = audit_db if audit_db is not None else db
    try:
        audit_service.record(
            target,
            action=action,
            entity_type="ruang_rapat",
            entity_id=entity_id,
            description=description,
            user_id=actor.id,
            ip_address=ip_address,
        )
        if target is not db:
            target.commit()
    except Exception:
        if target is not db:
            target.rollback()
        logger.exception("Gagal mencatat audit ruang rapat")


def _commit_with_audit(
    db: Session,
    audit_db: Session | None,
    *,
    action: str,
    entity_id: str,
    description: str,
    actor: User,
    ip_address: str | None,
) -> None:
    same_session = audit_db is None or audit_db is db
    if same_session:
        audit_service.record(
            db,
            action=action,
            entity_type="ruang_rapat",
            entity_id=entity_id,
            description=description,
            user_id=actor.id,
            ip_address=ip_address,
        )
    db.commit()
    if not same_session:
        _record_audit(
            db,
            audit_db,
            action=action,
            entity_id=entity_id,
            description=description,
            actor=actor,
            ip_address=ip_address,
        )


def _sync_result(booking_id: uuid.UUID | str, *, created: bool, updated: bool) -> RuangRapatSyncOut:
    return RuangRapatSyncOut(
        RuangRapatPTPNVIIIId=str(booking_id),
        created=created,
        updated=updated,
    )


def _naive(value: datetime) -> datetime:
    if value.tzinfo is not None:
        return value.replace(tzinfo=None)
    return value


def _is_approved(status: str | None) -> bool:
    return (status or "").strip().upper() == APPROVED_STATUS

def _validate_portal_meeting_for_checkin(
    ruang_db: Session, external_meeting_id: str
) -> bool:
    """Validate a Portal meeting for check-in.

    Checks via the provided ruang_db Session (obtained from get_ruang_rapat_db()):
    - Meeting exists in dbo.RuangRapat
    - IsActive = 1
    - Verifikasi = 'DISETUJUI' (approved)
    - Meeting date is today (in Asia/Jakarta timezone)

    Returns True if valid, raises ConflictError otherwise.
    """
    if not settings.RUANG_RAPAT_PORTAL_ENABLED:
        raise ConflictError(
            "Portal feature is not enabled",
            error_code="PORTAL_NOT_ENABLED",
        )

    # Query the approved meeting from the provided ruang_db Session
    try:
        row = ruang_db.execute(
            text(
                "SELECT RuangRapatPTPNVIIIId, NamaKegiatan, TanggalMulai, TanggalSelesai, "
                "JumlahPeserta, Verifikasi, IsActive "
                "FROM dbo.RuangRapat "
                "WHERE RuangRapatPTPNVIIIId = :id AND IsActive = 1"
            ),
            {"id": external_meeting_id},
        ).first()
    except Exception as exc:
        raise ConflictError(
            "Portal database error",
            error_code="RUANG_RAPAT_DB_UNAVAILABLE",
        ) from exc

    if row is None:
        raise ConflictError(
            "Portal meeting not found or not active",
            error_code="RUANG_RAPAT_MEETING_NOT_FOUND",
        )

    # Check approval status: Verifikasi must be 'DISETUJUI'
    verifikasi = str(row.Verifikasi).strip().upper() if row.Verifikasi else ""
    if verifikasi != "DISETUJUI":
        raise ConflictError(
            "Portal meeting is not approved",
            error_code="RUANG_RAPAT_NOT_APPROVED",
        )

    # Validate meeting date is today in Jakarta timezone
    tz = ZoneInfo(settings.TIMEZONE)
    today = datetime.now(tz).date()
    meeting_start = row.TanggalMulai
    meeting_end = row.TanggalSelesai

    # Handle both naive and aware datetimes
    if hasattr(meeting_start, 'date'):
        ms = meeting_start.date()
        me = meeting_end.date() if hasattr(meeting_end, 'date') else ms
    else:
        ms = meeting_start
        me = meeting_end

    if not (ms <= today <= me):
        raise ConflictError(
            "Portal meeting is not scheduled for today",
            error_code="EVENT_NOT_AVAILABLE",
        )

    return True


def _apply(row: RuangRapat, data: RuangRapatUpsert) -> None:
    row.BagianId = data.BagianId
    row.NamaBagian = data.NamaBagian
    row.TanggalMulai = _naive(data.TanggalMulai)
    row.TanggalSelesai = _naive(data.TanggalSelesai)
    row.JenisRuangRapat = data.JenisRuangRapat
    row.JumlahPeserta = data.JumlahPeserta
    row.PermintaanSnack = data.PermintaanSnack
    row.PermintaanMakan = data.PermintaanMakan
    row.Verifikasi = (data.Verifikasi or "").strip() or "Disetujui"
    row.Catatan = data.Catatan
    row.NamaKegiatan = data.NamaKegiatan
    row.DihadiriOleh = data.DihadiriOleh
    row.ReferensiNoSuratUndangan = data.ReferensiNoSuratUndangan
    row.FasilitasRapat = data.FasilitasRapat
    row.PermintaanSnackSore = data.PermintaanSnackSore
    row.PermintaanMakanSiang = data.PermintaanMakanSiang
    row.PermintaanMakanMalam = data.PermintaanMakanMalam
    row.NamaPengaju = data.NamaPengaju
    row.IsActive = True
    row.UpdatedAt = utcnow()


def _is_mssql(db: Session) -> bool:
    bind = db.get_bind()
    return bind is not None and bind.dialect.name == "mssql"


def _optional_bit(value: bool | None) -> int | None:
    if value is None:
        return None
    return 1 if value else 0


def _mssql_params(data: RuangRapatUpsert) -> dict:
    return {
        "id": str(data.RuangRapatPTPNVIIIId),
        "BagianId": str(data.BagianId) if data.BagianId else None,
        "NamaBagian": data.NamaBagian,
        "TanggalMulai": _naive(data.TanggalMulai),
        "TanggalSelesai": _naive(data.TanggalSelesai),
        "JenisRuangRapat": data.JenisRuangRapat,
        "JumlahPeserta": data.JumlahPeserta,
        "PermintaanSnack": 1 if data.PermintaanSnack else 0,
        "PermintaanMakan": 1 if data.PermintaanMakan else 0,
        "Verifikasi": (data.Verifikasi or "").strip() or "Disetujui",
        "Catatan": data.Catatan,
        "NamaKegiatan": data.NamaKegiatan,
        "DihadiriOleh": data.DihadiriOleh,
        "ReferensiNoSuratUndangan": data.ReferensiNoSuratUndangan,
        "FasilitasRapat": data.FasilitasRapat,
        "PermintaanSnackSore": _optional_bit(data.PermintaanSnackSore),
        "PermintaanMakanSiang": _optional_bit(data.PermintaanMakanSiang),
        "PermintaanMakanMalam": _optional_bit(data.PermintaanMakanMalam),
        "NamaPengaju": data.NamaPengaju,
        "UpdatedAt": utcnow().replace(tzinfo=None),
        "SyncedAt": utcnow().replace(tzinfo=None),
    }


def _mssql_upsert(db: Session, data: RuangRapatUpsert) -> bool:
    params = _mssql_params(data)
    exists = db.execute(
        text("SELECT 1 FROM dbo.RuangRapat WHERE RuangRapatPTPNVIIIId = :id"),
        {"id": params["id"]},
    ).first()
    if exists:
        db.execute(
            text(
                """
                UPDATE dbo.RuangRapat SET
                    BagianId = :BagianId,
                    NamaBagian = :NamaBagian,
                    TanggalMulai = :TanggalMulai,
                    TanggalSelesai = :TanggalSelesai,
                    JenisRuangRapat = :JenisRuangRapat,
                    JumlahPeserta = :JumlahPeserta,
                    PermintaanSnack = :PermintaanSnack,
                    PermintaanMakan = :PermintaanMakan,
                    Verifikasi = :Verifikasi,
                    Catatan = :Catatan,
                    NamaKegiatan = :NamaKegiatan,
                    DihadiriOleh = :DihadiriOleh,
                    ReferensiNoSuratUndangan = :ReferensiNoSuratUndangan,
                    FasilitasRapat = :FasilitasRapat,
                    PermintaanSnackSore = :PermintaanSnackSore,
                    PermintaanMakanSiang = :PermintaanMakanSiang,
                    PermintaanMakanMalam = :PermintaanMakanMalam,
                    NamaPengaju = :NamaPengaju,
                    IsActive = 1,
                    UpdatedAt = :UpdatedAt
                WHERE RuangRapatPTPNVIIIId = :id
                """
            ),
            params,
        )
        return False

    db.execute(
        text(
            """
            INSERT INTO dbo.RuangRapat (
                RuangRapatPTPNVIIIId, BagianId, NamaBagian, TanggalMulai, TanggalSelesai,
                JenisRuangRapat, JumlahPeserta, PermintaanSnack, PermintaanMakan, Verifikasi,
                Catatan, NamaKegiatan, DihadiriOleh, ReferensiNoSuratUndangan, FasilitasRapat,
                PermintaanSnackSore, PermintaanMakanSiang, PermintaanMakanMalam, NamaPengaju,
                IsActive, SyncedAt, UpdatedAt
            ) VALUES (
                :id, :BagianId, :NamaBagian, :TanggalMulai, :TanggalSelesai,
                :JenisRuangRapat, :JumlahPeserta, :PermintaanSnack, :PermintaanMakan, :Verifikasi,
                :Catatan, :NamaKegiatan, :DihadiriOleh, :ReferensiNoSuratUndangan, :FasilitasRapat,
                :PermintaanSnackSore, :PermintaanMakanSiang, :PermintaanMakanMalam, :NamaPengaju,
                1, :SyncedAt, :UpdatedAt
            )
            """
        ),
        params,
    )
    return True


def upsert_approved_booking(
    db: Session,
    *,
    data: RuangRapatUpsert,
    actor: User,
    ip_address: str | None,
    audit_db: Session | None = None,
) -> RuangRapatSyncOut:
    if not _is_approved(data.Verifikasi):
        raise ValidationAppError(
            "Hanya pengajuan berstatus Disetujui yang dapat disalin",
            error_code="RUANG_RAPAT_NOT_APPROVED",
        )

    _assert_not_production(db, "Upsert booking")

    booking_id = data.RuangRapatPTPNVIIIId
    if _is_mssql(db):
        try:
            created = _mssql_upsert(db, data)
        except IntegrityError:
            db.rollback()
            created = _mssql_upsert(db, data)
        action = "RUANG_RAPAT_CREATED" if created else "RUANG_RAPAT_UPDATED"
        _commit_with_audit(
            db,
            audit_db,
            action=action,
            entity_id=str(booking_id),
            description=f"Ruang rapat {booking_id} disalin dari Portal",
            actor=actor,
            ip_address=ip_address,
        )
        return _sync_result(booking_id, created=created, updated=not created)

    row = db.get(RuangRapat, booking_id)
    created = row is None
    if row is None:
        row = RuangRapat(
            RuangRapatPTPNVIIIId=booking_id,
            SyncedAt=utcnow(),
        )
        _apply(row, data)
        db.add(row)
        action = "RUANG_RAPAT_CREATED"
    else:
        _apply(row, data)
        action = "RUANG_RAPAT_UPDATED"

    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        row = db.get(RuangRapat, booking_id)
        if row is None:
            raise
        _apply(row, data)
        created = False
        action = "RUANG_RAPAT_UPDATED"
        db.flush()

    _commit_with_audit(
        db,
        audit_db,
        action=action,
        entity_id=str(booking_id),
        description=f"Ruang rapat {booking_id} disalin dari Portal",
        actor=actor,
        ip_address=ip_address,
    )
    return _sync_result(booking_id, created=created, updated=not created)


def deactivate_booking(
    db: Session,
    *,
    booking_id: uuid.UUID,
    actor: User,
    ip_address: str | None,
    audit_db: Session | None = None,
) -> RuangRapatSyncOut:
    _assert_not_production(db, "Delete booking")
    if _is_mssql(db):
        exists = db.execute(
            text("SELECT 1 FROM dbo.RuangRapat WHERE RuangRapatPTPNVIIIId = :id"),
            {"id": str(booking_id)},
        ).first()
        if exists is None:
            raise NotFoundError("Data ruang rapat tidak ditemukan", error_code="RUANG_RAPAT_NOT_FOUND")
        db.execute(
            text("DELETE FROM dbo.RuangRapat WHERE RuangRapatPTPNVIIIId = :id"),
            {"id": str(booking_id)},
        )
    else:
        row = db.get(RuangRapat, booking_id)
        if row is None:
            raise NotFoundError("Data ruang rapat tidak ditemukan", error_code="RUANG_RAPAT_NOT_FOUND")
        db.delete(row)

    _commit_with_audit(
        db,
        audit_db,
        action="RUANG_RAPAT_DELETED",
        entity_id=str(booking_id),
        description=f"Ruang rapat {booking_id} dihapus dari Portal",
        actor=actor,
        ip_address=ip_address,
    )
    return _sync_result(booking_id, created=False, updated=True)


def list_bookings(
    db: Session,
    *,
    bulan: int | None,
    tahun: int | None,
    search: str | None,
) -> list[RuangRapatOut]:
    query = db.query(RuangRapat).filter(
        RuangRapat.IsActive == True,
        func.upper(func.ltrim(func.rtrim(RuangRapat.Verifikasi))) == APPROVED_STATUS,
    )
    if bulan is not None:
        query = query.filter(extract("month", RuangRapat.TanggalMulai) == bulan)
    if tahun is not None:
        query = query.filter(extract("year", RuangRapat.TanggalMulai) == tahun)
    if search:
        term = f"%{search.strip()}%"
        query = query.filter(
            or_(
                RuangRapat.NamaKegiatan.ilike(term),
                RuangRapat.NamaPengaju.ilike(term),
                RuangRapat.NamaBagian.ilike(term),
                RuangRapat.JenisRuangRapat.ilike(term),
            )
        )
    rows = query.order_by(RuangRapat.TanggalMulai.asc(), RuangRapat.NamaKegiatan.asc()).all()
    return [RuangRapatOut.model_validate(row) for row in rows]


def get_booking(db: Session, booking_id: uuid.UUID) -> RuangRapatOut:
    row = db.get(RuangRapat, booking_id)
    if row is None or not row.IsActive or not _is_approved(row.Verifikasi):
        raise NotFoundError("Data ruang rapat tidak ditemukan", error_code="RUANG_RAPAT_NOT_FOUND")
    return RuangRapatOut.model_validate(row)
